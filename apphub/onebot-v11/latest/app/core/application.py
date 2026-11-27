"""应用组装：持有全局依赖，提供统一的 startup / shutdown 生命周期。"""
from __future__ import annotations

import logging

from app.account.manager import AccountManager
from app.adapters.registry import available_adapters
from app.config import Settings
from app.core.api_dispatcher import ApiDispatcher
from app.core.event_bus import EventBus

logger = logging.getLogger("app")


class OneBotApp:
    """框架运行时容器。所有路由通过 app.state.onebot 访问这里。"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.event_bus = EventBus()
        self.accounts = AccountManager(settings, self.event_bus)
        self.api = ApiDispatcher(self.accounts)
        self.started = False

    async def startup(self) -> None:
        if self.started:
            return
        logger.info("启动 OneBot 框架，可用适配器: %s", ", ".join(available_adapters()))
        await self.accounts.start_all()
        self.started = True

    async def shutdown(self) -> None:
        if not self.started:
            return
        await self.accounts.shutdown()
        self.started = False

    def status(self) -> dict:
        return {
            "started": self.started,
            "active_account": self.accounts.active_id,
            "adapters": available_adapters(),
            "api_actions": self.api.actions(),
        }
