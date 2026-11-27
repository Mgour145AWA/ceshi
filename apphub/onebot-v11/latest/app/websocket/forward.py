"""正向 WebSocket：框架作为服务端，客户端（如机器人业务程序）主动连接。

约定（OneBot v11 正向 WS 通用实践）：
  - 连接后持续推送事件 JSON（与 HTTP POST 事件结构一致）；
  - 客户端可发送 {"action":..., "params":..., "echo":...} 调用 API，
    服务端回 {"status":..., "retcode":..., "data":..., "echo":...}。
"""
from __future__ import annotations

import asyncio
import hmac
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.application import OneBotApp
from app.core.event_bus import EventBus

logger = logging.getLogger("ws.forward")

router = APIRouter(tags=["OneBot Forward WebSocket"])


def _authorized(ws: WebSocket, app: OneBotApp) -> bool:
    expected = app.settings.onebot.access_token
    if not expected:
        return True
    supplied = ws.query_params.get("access_token", "")
    header = ws.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        supplied = header[7:].strip()
    return hmac.compare_digest(supplied, expected)


@router.websocket("/ws")
async def forward_ws(ws: WebSocket) -> None:
    app: OneBotApp = ws.app.state.onebot
    if not _authorized(ws, app):
        await ws.close(code=4403)
        return
    await ws.accept()
    app.accounts.set_ws_ready(True)
    sid, queue = app.event_bus.subscribe()
    logger.info("正向 WS 客户端接入，订阅者=%s", sid)

    async def sender() -> None:
        while True:
            event = await queue.get()
            await ws.send_json(event.to_dict())

    async def receiver() -> None:
        while True:
            text = await ws.receive_text()
            try:
                import json

                payload = json.loads(text)
            except Exception:
                await ws.send_json(
                    {"status": "failed", "retcode": 100, "data": None, "message": "invalid json"}
                )
                continue
            result = await app.api.call(payload.get("action", ""), payload.get("params") or {})
            if "echo" in payload:
                result["echo"] = payload["echo"]
            await ws.send_json(result)

    try:
        await asyncio.gather(sender(), receiver())
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        app.event_bus.unsubscribe(sid)
        logger.info("正向 WS 客户端断开，订阅者=%s", sid)
