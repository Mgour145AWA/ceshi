"""官方 QQ 开放平台 Bot 适配器【骨架 / SKELETON】。

重要说明：
- 官方开放平台 Bot 与 OneBot v11 是两套不同体系：官方用 Webhook 回调 + 官方 API，
  事件结构、消息段类型、消息 ID 语义均与 OneBot v11 不同，需要做语义映射。
- 本文件只搭好接口骨架与映射占位，不实现任何真实网络调用。
- APPID / Secret 必须从环境变量或配置注入，本仓库不含任何凭据。
  环境变量：ONEBOT_ADAPTER__OFFICIAL_APP_ID / ONEBOT_ADAPTER__OFFICIAL_APP_SECRET
"""
from __future__ import annotations

from typing import Any

from app.models.message import Message

from .base import AccountStatus, ProtocolAdapter


class OfficialBotAdapter(ProtocolAdapter):
    """官方 Bot 适配器骨架：方法已定义，真实接入需按 TODO 补全。"""

    def __init__(
        self,
        account_id: str,
        app_id: str = "",
        app_secret: str = "",
        **options: Any,
    ) -> None:
        super().__init__(account_id, **options)
        self.app_id = app_id
        self.app_secret = app_secret
        self._access_token: str = ""

    async def connect(self) -> None:
        # TODO: 1) 用 app_id + app_secret 调用官方接口换取 access_token；
        #       2) 配置 Webhook 回调地址（需公网可达 / 内网穿透）；
        #       3) 启动回调事件接收服务并把官方事件映射为 OneBot 事件后 self.emit(...)。
        raise NotImplementedError(
            "OfficialBotAdapter.connect: 官方 Bot 接入为骨架，需按 TODO 实现凭据换取与 Webhook 回调映射"
        )

    async def disconnect(self) -> None:
        self._closed = True
        self._access_token = ""

    async def get_status(self) -> AccountStatus:
        # TODO: 依据官方 token 有效性与回调心跳判活，不可仅凭进程存活返回在线
        return AccountStatus(
            account_id=self.account_id,
            protocol_online=bool(self._access_token),
            logged_in=bool(self._access_token),
            detail="official bot skeleton - not connected",
        )

    async def send_private_msg(self, user_id: str, message: Message) -> int:
        # TODO: 映射为官方「发送单聊消息」API（官方需 openid，user_id 需先做转换）
        raise NotImplementedError("OfficialBotAdapter.send_private_msg: 骨架未实现")

    async def send_group_msg(self, group_id: str, message: Message) -> int:
        # TODO: 映射为官方「发送群聊消息」API
        raise NotImplementedError("OfficialBotAdapter.send_group_msg: 骨架未实现")

    async def get_login_info(self) -> dict[str, Any]:
        # TODO: 通过官方 /users/{openid} 等接口获取机器人自身信息
        raise NotImplementedError("OfficialBotAdapter.get_login_info: 骨架未实现")

    @staticmethod
    def map_official_event(payload: dict[str, Any]) -> dict[str, Any]:
        """官方事件 -> OneBot v11 事件的字段映射占位（供后续实现复用）。"""
        # TODO: 按官方事件 op / t / d 结构映射到 post_type / message_type / sender 等字段
        return {"raw": payload}
