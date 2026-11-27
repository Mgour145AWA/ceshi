"""OneBot v11 API 分发器：action -> handler 路由与统一响应封装。

所有 handler 签名统一为 async (params: dict) -> Any，返回业务数据；
由 call() 包装成 OneBot 标准响应：{status, retcode, data, echo}。
"""
from __future__ import annotations

import logging
from typing import Any, Awaitable, Callable

from app.account.manager import AccountManager
from app.adapters.base import ProtocolAdapter
from app.models.message import parse_message

logger = logging.getLogger("api.dispatcher")

Handler = Callable[[dict[str, Any]], Awaitable[Any]]


class ApiError(Exception):
    """API 业务异常，携带 OneBot retcode。"""

    def __init__(self, message: str, retcode: int = 100) -> None:
        super().__init__(message)
        self.message = message
        self.retcode = retcode


class ApiDispatcher:
    """常用 OneBot v11 HTTP API 集合。"""

    def __init__(self, manager: AccountManager) -> None:
        self.manager = manager
        self._handlers: dict[str, Handler] = {}
        self._register_defaults()

    def register(self, action: str, handler: Handler) -> None:
        self._handlers[action] = handler

    def _adapter(self, params: dict[str, Any]) -> ProtocolAdapter:
        adapter = self.manager.get_adapter(params.get("account_id"))
        if adapter is None:
            raise ApiError("no online adapter available", 1400)
        return adapter

    def _register_defaults(self) -> None:
        self.register("send_private_msg", self._send_private)
        self.register("send_group_msg", self._send_group)
        self.register("send_msg", self._send_msg)
        self.register("get_login_info", self._get_login_info)
        self.register("get_status", self._get_status)
        self.register("get_version_info", self._get_version_info)
        self.register("get_friend_list", self._get_friend_list)
        self.register("get_group_list", self._get_group_list)
        self.register("delete_msg", self._not_supported)
        self.register("get_msg", self._not_supported)

    # ---------- 消息 ----------
    async def _send_private(self, params: dict[str, Any]) -> Any:
        user_id = str(params.get("user_id", ""))
        if not user_id:
            raise ApiError("missing user_id", 100)
        mid = await self._adapter(params).send_private_msg(
            user_id, parse_message(params.get("message"))
        )
        return {"message_id": mid}

    async def _send_group(self, params: dict[str, Any]) -> Any:
        group_id = str(params.get("group_id", ""))
        if not group_id:
            raise ApiError("missing group_id", 100)
        mid = await self._adapter(params).send_group_msg(
            group_id, parse_message(params.get("message"))
        )
        return {"message_id": mid}

    async def _send_msg(self, params: dict[str, Any]) -> Any:
        msg_type = params.get("message_type")
        if msg_type == "private":
            return await self._send_private(params)
        if msg_type == "group":
            return await self._send_group(params)
        raise ApiError("message_type must be private or group", 100)

    # ---------- 账号与状态 ----------
    async def _get_login_info(self, params: dict[str, Any]) -> Any:
        return await self._adapter(params).get_login_info()

    async def _get_status(self, params: dict[str, Any]) -> Any:
        accounts = await self.manager.snapshot()
        active = next((a for a in accounts if a.get("is_active")), None)
        return {
            # online 使用严格判据；active 账号四层全绿才为真，避免假在线
            "online": bool(active and active.get("online")),
            "active_account_id": self.manager.active_id,
            "accounts": accounts,
        }

    async def _get_version_info(self, params: dict[str, Any]) -> Any:
        from app import __version__

        return {
            "app_name": "onebot-v11-framework",
            "app_version": __version__,
            "protocol_version": "v11",
            "python": True,
        }

    async def _get_friend_list(self, params: dict[str, Any]) -> Any:
        # 适配器未提供好友列表能力时返回空列表，保持协议兼容
        return []

    async def _get_group_list(self, params: dict[str, Any]) -> Any:
        return []

    async def _not_supported(self, params: dict[str, Any]) -> Any:
        raise ApiError("action not supported by current adapter", 1404)

    # ---------- 统一入口 ----------
    async def call(self, action: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """执行 API，返回 OneBot 标准响应体（不含 echo）。"""
        params = params or {}
        handler = self._handlers.get(action)
        if handler is None:
            return {
                "status": "failed",
                "retcode": 1404,
                "data": None,
                "message": f"unsupported action: {action}",
            }
        try:
            data = await handler(params)
            return {"status": "ok", "retcode": 0, "data": data}
        except ApiError as exc:
            logger.warning("API %s 业务失败: %s", action, exc.message)
            return {
                "status": "failed",
                "retcode": exc.retcode,
                "data": None,
                "message": exc.message,
            }
        except NotImplementedError as exc:
            return {
                "status": "failed",
                "retcode": 1404,
                "data": None,
                "message": str(exc),
            }
        except Exception as exc:
            logger.exception("API %s 执行异常", action)
            return {
                "status": "failed",
                "retcode": 100,
                "data": None,
                "message": repr(exc),
            }

    def actions(self) -> list[str]:
        return sorted(self._handlers)
