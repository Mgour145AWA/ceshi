"""协议适配器抽象层（核心接口）。

所有具体适配器（Mock / 官方 Bot / NTQQ）都必须实现此接口。
框架核心只依赖本接口，因此更换协议实现无需修改上层代码。
"""
from __future__ import annotations

import abc
import asyncio
from dataclasses import dataclass, field
from typing import Any

from app.models.event import BaseEvent
from app.models.message import Message


@dataclass
class AccountStatus:
    """适配器自报的账号状态。protocol_online 是最严格的协议层判据。"""

    account_id: str
    protocol_online: bool = False
    logged_in: bool = False
    qrcode_required: bool = False  # 需要扫码
    detail: str = ""


class ProtocolAdapter(abc.ABC):
    """OneBot 协议端与具体 QQ 实现之间的抽象边界。

    生命周期：connect() -> （持续向 inbound_events 投递事件）-> disconnect()。
    上行调用：send_private_msg / send_group_msg 等由核心 API 分发器调用。
    """

    def __init__(self, account_id: str, **options: Any) -> None:
        self.account_id = account_id
        self.options = options
        # 适配器把收到的事件放入该队列，核心统一消费并分发
        self.inbound_events: asyncio.Queue[BaseEvent] = asyncio.Queue()
        self._closed = False

    # ---------- 生命周期 ----------
    @abc.abstractmethod
    async def connect(self) -> None:
        """建立与 QQ 实现层的连接，失败应抛出异常。"""

    @abc.abstractmethod
    async def disconnect(self) -> None:
        """断开连接并清理资源。"""

    @abc.abstractmethod
    async def get_status(self) -> AccountStatus:
        """返回账号状态，必须如实反馈协议层是否在线。"""

    # ---------- 上行 API ----------
    @abc.abstractmethod
    async def send_private_msg(self, user_id: str, message: Message) -> int:
        """发送私聊消息，返回 message_id。"""

    @abc.abstractmethod
    async def send_group_msg(self, group_id: str, message: Message) -> int:
        """发送群消息，返回 message_id。"""

    @abc.abstractmethod
    async def get_login_info(self) -> dict[str, Any]:
        """返回登录账号信息 {"user_id": ..., "nickname": ...}。"""

    # ---------- 通用能力 ----------
    async def is_alive(self) -> bool:
        """默认协议层判据：状态中 protocol_online 为真。"""
        try:
            return (await self.get_status()).protocol_online
        except Exception:
            return False

    def emit(self, event: BaseEvent) -> None:
        """适配器收到事件时调用此方法投递给核心。"""
        if not self._closed:
            self.inbound_events.put_nowait(event)

    @property
    def closed(self) -> bool:
        return self._closed

    def __repr__(self) -> str:  # pragma: no cover
        return f"<{self.__class__.__name__} account={self.account_id}>"
