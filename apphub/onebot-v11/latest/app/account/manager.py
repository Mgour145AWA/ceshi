"""账号运行时管理器：连接生命周期、自动重连、多账号热备切换、提醒推送。"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from app.adapters.base import ProtocolAdapter
from app.adapters.registry import create_adapter
from app.config import Settings
from app.core.event_bus import EventBus
from app.models.event import MetaEvent, NoticeEvent

from .health import LayeredHealth

logger = logging.getLogger("account.manager")


@dataclass
class AccountRuntime:
    """单个账号的运行时状态。"""

    account_id: str
    adapter: ProtocolAdapter
    role: str = "active"
    priority: int = 100
    enabled: bool = True
    qq: str = ""
    connected: bool = False
    fail_count: int = 0
    reconnect_delay: float = 1.0
    last_error: str = ""
    pump_task: asyncio.Task | None = None
    health: LayeredHealth = field(default_factory=lambda: LayeredHealth(account_id=""))


class AccountManager:
    """管理所有账号适配器，负责重连与热备。"""

    def __init__(self, settings: Settings, event_bus: EventBus) -> None:
        self.settings = settings
        self.event_bus = event_bus
        self.accounts: dict[str, AccountRuntime] = {}
        self._monitor_task: asyncio.Task | None = None
        self._http_ready = False  # L2：由主程序在 FastAPI 启动后置真
        self._ws_ready = False  # L3：由 WS 通道（正向/反向）报告
        self._active_id: str = ""  # 当前承担主用角色的账号
        self._build()

    def _build(self) -> None:
        for cfg in self.settings.accounts:
            adapter = create_adapter(
                cfg.account_id,
                cfg.adapter,
                self.settings,
                qq=cfg.qq,
            )
            self.accounts[cfg.account_id] = AccountRuntime(
                account_id=cfg.account_id,
                adapter=adapter,
                role=cfg.role,
                priority=cfg.priority,
                enabled=cfg.enabled,
                qq=cfg.qq,
            )
        # 选主：enabled 且 role=active 中 priority 最小者
        candidates = [
            a for a in self.accounts.values() if a.enabled and a.role == "active"
        ]
        if candidates:
            self._active_id = min(candidates, key=lambda a: a.priority).account_id
        elif self.accounts:
            self._active_id = next(iter(self.accounts)).account_id

    # ---------- 生命周期 ----------
    async def start_all(self) -> None:
        for rt in self.accounts.values():
            if not rt.enabled:
                continue
            await self._connect_one(rt)
        self._monitor_task = asyncio.create_task(
            self._monitor_loop(), name="account-monitor"
        )
        logger.info("账号管理器启动，主用账号=%s", self._active_id)

    async def shutdown(self) -> None:
        if self._monitor_task:
            self._monitor_task.cancel()
        for rt in self.accounts.values():
            if rt.pump_task:
                rt.pump_task.cancel()
            try:
                await rt.adapter.disconnect()
            except Exception as exc:  # pragma: no cover
                logger.warning("断开账号 %s 出错: %s", rt.account_id, exc)

    # ---------- 连接与事件泵 ----------
    async def _connect_one(self, rt: AccountRuntime) -> bool:
        try:
            await rt.adapter.connect()
            rt.connected = True
            rt.fail_count = 0
            rt.last_error = ""
            rt.reconnect_delay = 1.0
            # 事件泵：把适配器入站事件转发到全局事件总线
            if rt.pump_task is None or rt.pump_task.done():
                rt.pump_task = asyncio.create_task(
                    self._pump(rt), name=f"pump-{rt.account_id}"
                )
            self._notify(rt, "reconnected", f"账号 {rt.account_id} 已连接")
            return True
        except NotImplementedError as exc:
            # 骨架/预留适配器：明确提示，不做无效重连
            rt.last_error = str(exc)
            logger.warning("账号 %s 适配器未实现: %s", rt.account_id, exc)
            self._notify(rt, "adapter_not_implemented", str(exc), level="warning")
            return False
        except Exception as exc:
            rt.fail_count += 1
            rt.last_error = repr(exc)
            logger.warning("账号 %s 连接失败: %s", rt.account_id, exc)
            return False

    async def _pump(self, rt: AccountRuntime) -> None:
        """持续从适配器队列取事件并发布，异常自动重连。"""
        try:
            while True:
                event = await rt.adapter.inbound_events.get()
                self.event_bus.publish(event)
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # pragma: no cover
            logger.exception("账号 %s 事件泵异常: %s", rt.account_id, exc)

    # ---------- 监控 / 重连 / 热备 ----------
    async def _monitor_loop(self) -> None:
        try:
            while True:
                await asyncio.sleep(3)
                for rt in self.accounts.values():
                    if not rt.enabled:
                        continue
                    alive = False
                    try:
                        alive = await asyncio.wait_for(
                            rt.adapter.is_alive(), timeout=2.0
                        )
                    except Exception as exc:
                        rt.last_error = repr(exc)
                    if alive:
                        rt.health = self._probe_health(rt)
                        if not rt.connected:
                            rt.connected = True
                        continue
                    # 判死：协议层不在线
                    was_connected = rt.connected
                    rt.connected = False
                    rt.health = self._probe_health(rt)
                    if was_connected:
                        self._notify(rt, "offline", f"账号 {rt.account_id} 协议层掉线", level="error")
                        self._maybe_failover(rt)
                    await self._reconnect_with_backoff(rt)
        except asyncio.CancelledError:
            pass

    async def _reconnect_with_backoff(self, rt: AccountRuntime) -> None:
        ok = await self._connect_one(rt)
        if ok:
            return
        # 扫码提醒：适配器状态里标记需要扫码
        try:
            status = await rt.adapter.get_status()
            if status.qrcode_required:
                self._notify(rt, "qrcode_required", "登录态失效，需要扫码登录", level="warning")
        except Exception:
            pass
        delay = min(rt.reconnect_delay, 60.0)
        rt.reconnect_delay = min(delay * 2, 60.0)
        await asyncio.sleep(delay)

    def _maybe_failover(self, failed: AccountRuntime) -> None:
        """主用账号掉线时，从热备中按优先级选一个顶上。"""
        if failed.account_id != self._active_id:
            return
        standbys = [
            a
            for a in self.accounts.values()
            if a.enabled and a.account_id != failed.account_id and a.connected
        ]
        if not standbys:
            return
        # 优先 role=standby 的，其次按 priority
        standbys.sort(key=lambda a: (a.role != "standby", a.priority))
        new_active = standbys[0]
        old = self._active_id
        self._active_id = new_active.account_id
        self._notify(
            new_active,
            "failover",
            f"主用账号 {old} 掉线，已切换到热备 {new_active.account_id}",
            level="warning",
        )

    def _probe_health(self, rt: AccountRuntime) -> LayeredHealth:
        """生成四层健康快照。

        监控循环处于异步上下文，不能在此同步等待；协议层用最近一次连接状态
        （由 is_alive 轮询刷新），HTTP/WS 层由外部 set_*_ready 报告。
        需要即时精确判据时请用异步的 snapshot()。
        """
        return LayeredHealth(
            account_id=rt.account_id,
            process=True,
            http=self._http_ready,
            ws=self._ws_ready,
            protocol=rt.connected,
            logged_in=rt.connected,
            qrcode_required=False,
            detail=rt.last_error,
        )

    def _notify(
        self, rt: AccountRuntime, subtype: str, message: str, level: str = "info"
    ) -> None:
        """把掉线/扫码/切换提醒作为通知事件推送到事件总线。"""
        event = NoticeEvent(
            self_id=rt.qq or rt.account_id,
            notice_type="bot_status",
            subtype=subtype,
            user_id=rt.qq or "0",
            message=message,
            level=level,
        )
        self.event_bus.publish(event)

    # ---------- 查询 ----------
    def set_http_ready(self, ready: bool) -> None:
        self._http_ready = ready

    def set_ws_ready(self, ready: bool) -> None:
        self._ws_ready = ready

    @property
    def active_id(self) -> str:
        return self._active_id

    def active_adapter(self) -> ProtocolAdapter | None:
        rt = self.accounts.get(self._active_id)
        return rt.adapter if rt and rt.connected else None

    def get_adapter(self, account_id: str | None = None) -> ProtocolAdapter | None:
        rt = self.accounts.get(account_id or self._active_id)
        return rt.adapter if rt and rt.connected else None

    async def snapshot(self) -> list[dict[str, Any]]:
        """供 WebUI / get_status 使用的全账号四层健康快照。"""
        result = []
        for rt in self.accounts.values():
            try:
                status = await rt.adapter.get_status()
            except NotImplementedError:
                from app.adapters.base import AccountStatus

                status = AccountStatus(
                    account_id=rt.account_id,
                    protocol_online=False,
                    detail="adapter not implemented",
                )
            except Exception as exc:
                from app.adapters.base import AccountStatus

                status = AccountStatus(
                    account_id=rt.account_id, protocol_online=False, detail=repr(exc)
                )
            health = LayeredHealth.from_status(
                rt.account_id,
                status,
                process=True,
                http=self._http_ready,
                ws=self._ws_ready,
            )
            rt.health = health
            item = health.to_dict()
            item.update(
                {
                    "role": rt.role,
                    "priority": rt.priority,
                    "is_active": rt.account_id == self._active_id,
                    "adapter": rt.adapter.__class__.__name__,
                    "qq": rt.qq,
                    "last_error": rt.last_error,
                }
            )
            result.append(item)
        return result
