"""OneBot v11 HTTP API 路由。

支持三种调用形式：
  POST /              {"action":"send_private_msg","params":{...}}
  POST /api           同上
  POST /send_private_msg   {"user_id":..., "message":...}  （action 作为路径）
鉴权：查询参数 ?access_token= 或 Header Authorization: Bearer <token>。
"""
from __future__ import annotations

import hmac
from typing import Any

from fastapi import APIRouter, Request

from app.core.application import OneBotApp

router = APIRouter(tags=["OneBot HTTP API"])


def _app(request: Request) -> OneBotApp:
    return request.app.state.onebot


def _authorized(request: Request) -> bool:
    expected = _app(request).settings.onebot.access_token
    if not expected:
        return True  # 未配置令牌时不鉴权（本地开发）
    supplied = request.query_params.get("access_token", "")
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        supplied = header[7:].strip()
    return hmac.compare_digest(supplied, expected)


async def _handle(payload: dict[str, Any], request: Request) -> dict[str, Any]:
    if not _authorized(request):
        return {"status": "failed", "retcode": 1403, "data": None, "message": "forbidden"}
    action = payload.get("action", "")
    if not action:
        return {"status": "failed", "retcode": 100, "data": None, "message": "missing action"}
    result = await _app(request).api.call(action, payload.get("params") or {})
    if "echo" in payload:
        result["echo"] = payload["echo"]
    return result


@router.post("/")
async def root(payload: dict[str, Any], request: Request) -> dict[str, Any]:
    return await _handle(payload, request)


@router.post("/api")
async def api(payload: dict[str, Any], request: Request) -> dict[str, Any]:
    return await _handle(payload, request)


@router.post("/{action}")
async def action_route(action: str, request: Request) -> dict[str, Any]:
    """REST 风格：/send_private_msg 等，body 直接是 params。"""
    if action in {"_", "api"}:  # 避免与上面路由冲突的兜底
        return {"status": "failed", "retcode": 1404, "data": None}
    try:
        params = await request.json()
    except Exception:
        params = {}
    return await _handle({"action": action, "params": params}, request)
