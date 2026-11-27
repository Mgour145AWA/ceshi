"""NTQQ 私有协议适配器【接口预留 / 明确标注不实现】。

=====================================================================
范围声明（重要）：
  本工程不包含、也不打算包含任何 QQ 私有协议（NTQQ / 服务端通信协议）的
  逆向实现。私有协议逆向通常违反QQ软件许可与平台服务协议，并可能带来账号
  封禁与法律风险，因此不在此次实现范围。

  本文件仅定义「如果未来接入某种 NTQQ 协议实现（例如外部 Sidecar 进程、
  本地 NTQQ 插件桥接）」时应遵循的适配器接口占位，便于第三方按此契约注入
  自己的实现。所有方法默认抛出 NotImplementedError。
=====================================================================
"""
from __future__ import annotations

from typing import Any

from app.models.message import Message

from .base import AccountStatus, ProtocolAdapter


class NTQQAdapter(ProtocolAdapter):
    """NTQQ 私有协议适配器占位。

    第三方若要接入自有协议实现，可继承本类并覆盖下列方法；
    默认实现全部拒绝，确保框架不会在无意中使用未授权的私有协议。
    """

    def __init__(self, account_id: str, **options: Any) -> None:
        super().__init__(account_id, **options)
        self._not_impl = (
            "NTQQAdapter 为接口预留：私有协议逆向不在本工程实现范围，"
            "请继承本类并注入你自有的、合规的协议实现。"
        )

    async def connect(self) -> None:
        raise NotImplementedError(self._not_impl)

    async def disconnect(self) -> None:
        self._closed = True

    async def get_status(self) -> AccountStatus:
        return AccountStatus(
            account_id=self.account_id,
            protocol_online=False,
            logged_in=False,
            detail="NTQQ adapter is interface-only (private protocol out of scope)",
        )

    async def send_private_msg(self, user_id: str, message: Message) -> int:
        raise NotImplementedError(self._not_impl)

    async def send_group_msg(self, group_id: str, message: Message) -> int:
        raise NotImplementedError(self._not_impl)

    async def get_login_info(self) -> dict[str, Any]:
        raise NotImplementedError(self._not_impl)
