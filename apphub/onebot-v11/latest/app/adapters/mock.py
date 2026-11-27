"""Mock 协议适配器：完全可工作的本地测试实现。

不连接任何真实 QQ 服务，用于在没有凭据的环境下验证框架全链路：
启动后模拟登录、定时产出 heartbeat 元事件与模拟私聊/群消息事件；
send_* 返回递增 message_id 并把消息作为 echo 事件回投到事件总线。
"""
from __future__ import annotations

import asyncio
import itertools
from typing import Any

from app.models.event import BaseEvent, MessageEvent, MetaEvent, NoticeEvent
from app.models.message import Message, parse_message

from .base import AccountStatus, ProtocolAdapter


class MockAdapter(ProtocolAdapter):
    """可工作的测试适配器，模拟一个稳定在线的账号。"""

    def __init__(self, account_id: str, qq: str = "10000", heartbeat_interval: int = 5000, **options: Any) -> None:
        super().__init__(account_id, **options)
        self._qq = qq or "10000"
        self._heartbeat_interval = max(1000, heartbeat_interval)
        self._online = False
        self._ids = itertools.count(1)
        self._tasks: list[asyncio.Task] = []
        self._fail_send: bool = bool(options.get("fail_send", False))  # 便于测试失败路径

    async def connect(self) -> None:
        if self._online:
            return
        self._online = True
        self.emit(
            MetaEvent(self_id=self._qq, meta_event_type="lifecycle", subtype="connect")
        )
        self._tasks = [
            asyncio.create_task(self._heartbeat_loop(), name=f"mock-heartbeat-{self.account_id}"),
            asyncio.create_task(self._traffic_loop(), name=f"mock-traffic-{self.account_id}"),
        ]

    async def disconnect(self) -> None:
        self._online = False
        self._closed = True
        for task in self._tasks:
            task.cancel()
        self._tasks.clear()

    async def get_status(self) -> AccountStatus:
        return AccountStatus(
            account_id=self.account_id,
            protocol_online=self._online,
            logged_in=self._online,
            qrcode_required=False,
            detail="mock adapter (no real QQ connection)",
        )

    async def send_private_msg(self, user_id: str, message: Message) -> int:
        if self._fail_send:
            raise RuntimeError("mock: forced send failure")
        mid = next(self._ids)
        # 回投一条 message_sent 通知事件，便于验证事件通道闭环
        self.emit(
            NoticeEvent(
                self_id=self._qq,
                notice_type="message_sent",
                subtype="private",
                user_id=str(user_id),
            )
        )
        return mid

    async def send_group_msg(self, group_id: str, message: Message) -> int:
        if self._fail_send:
            raise RuntimeError("mock: forced send failure")
        mid = next(self._ids)
        self.emit(
            NoticeEvent(
                self_id=self._qq,
                notice_type="message_sent",
                subtype="group",
                group_id=str(group_id),
            )
        )
        return mid

    async def get_login_info(self) -> dict[str, Any]:
        return {"user_id": self._qq, "nickname": f"MockBot-{self._qq}"}

    async def _heartbeat_loop(self) -> None:
        try:
            while self._online:
                await asyncio.sleep(self._heartbeat_interval / 1000)
                self.emit(
                    MetaEvent(
                        self_id=self._qq,
                        meta_event_type="heartbeat",
                        interval=self._heartbeat_interval,
                        status={"online": self._online},
                    )
                )
        except asyncio.CancelledError:
            pass

    async def _traffic_loop(self) -> None:
        """每 15 秒产生一条模拟消息，方便在 WebUI / WS 观察事件流。"""
        try:
            while self._online:
                await asyncio.sleep(15)
                msg = parse_message("[CQ:at,qq=10000] hello from mock")
                self.emit(
                    MessageEvent(
                        self_id=self._qq,
                        message_type="private",
                        user_id="123456",
                        message=msg,
                        raw_message=msg.to_cqcode(),
                    )
                )
        except asyncio.CancelledError:
            pass
