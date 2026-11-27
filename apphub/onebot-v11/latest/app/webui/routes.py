"""WebUI 状态面板：账号在线态、事件日志、配置查看（脱敏）。"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse

from app.core.application import OneBotApp

router = APIRouter(prefix="/webui", tags=["WebUI"])

_TEMPLATE = Path(__file__).parent / "templates" / "index.html"


def _app(request: Request) -> OneBotApp:
    return request.app.state.onebot


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
@router.get("", response_class=HTMLResponse, include_in_schema=False)
async def index(request: Request) -> HTMLResponse:
    return HTMLResponse(_TEMPLATE.read_text(encoding="utf-8"))


@router.get("/api/status")
async def status(request: Request) -> JSONResponse:
    app = _app(request)
    accounts = await app.accounts.snapshot()
    return JSONResponse(
        {
            "framework": app.status(),
            "active_account": app.accounts.active_id,
            "accounts": accounts,
        }
    )


@router.get("/api/events")
async def events(request: Request, limit: int = 50) -> JSONResponse:
    return JSONResponse({"events": _app(request).event_bus.recent(limit)})


@router.get("/api/config")
async def config(request: Request) -> JSONResponse:
    # summary() 已对令牌/密钥做布尔化脱敏，不返回明文
    return JSONResponse(_app(request).settings.summary())
