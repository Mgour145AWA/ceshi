"""应用主入口：FastAPI 组装、生命周期、健康检查。"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api.http_api import router as http_api_router
from app.config import settings
from app.core.application import OneBotApp
from app.webui.routes import router as webui_router
from app.websocket.forward import router as forward_ws_router
from app.websocket.reverse import ReverseWsManager

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
logger = logging.getLogger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动：初始化账号与适配器、置位 HTTP 就绪、拉起反向 WS；关闭时逆序清理。"""
    onebot: OneBotApp = app.state.onebot
    await onebot.startup()
    onebot.accounts.set_http_ready(True)
    reverse = ReverseWsManager(onebot)
    await reverse.start_all()
    app.state.reverse_ws = reverse
    logger.info("OneBot v11 框架已就绪 (v%s)", __version__)
    try:
        yield
    finally:
        await reverse.stop_all()
        onebot.accounts.set_http_ready(False)
        await onebot.shutdown()
        logger.info("OneBot v11 框架已停止")


def create_app() -> FastAPI:
    app = FastAPI(
        title="OneBot v11 Framework",
        version=__version__,
        description="对标 NapCat 的 OneBot v11 协议端框架（Python + FastAPI）",
        lifespan=lifespan,
    )
    app.state.onebot = OneBotApp(settings)

    # 健康检查：L1 进程 + L2 HTTP；不声称协议层在线（见分层判据文档）
    @app.get("/healthz", include_in_schema=False)
    async def healthz() -> dict:
        return {"status": "up", "framework_ready": app.state.onebot.started}

    @app.get("/", include_in_schema=False)
    async def home() -> dict:
        return {
            "name": "OneBot v11 Framework",
            "version": __version__,
            "docs": "/docs",
            "webui": "/webui",
            "api": "POST / (OneBot action)",
            "ws": "/ws",
        }

    # 路由注册顺序：webui 先于 http_api 的 /{action} 通配，避免 /webui 被吞
    if settings.webui_enabled:
        app.include_router(webui_router)
    app.include_router(forward_ws_router)
    app.include_router(http_api_router)
    return app


app = create_app()
