"""反向 WebSocket 客户端：框架作为客户端主动连接业务程序提供的 WS 地址。

配置：config.yaml 中 onebot.ws_reverse_urls: ["ws://host:port/ws/"]。
行为：
  - 建立连接后订阅事件总线，把事件推送到对端；
  - 接收对端下发的 API 调用请求并回包；
  - 断线按指数退避自动重连（1s -> 2s -> ... -> 60s）。
"""
from __future__ import annotations

import asyncio
import json
import logging

import websockets
from fastapi import APIRouter

from app.core.application import OneBotApp

logger = logging.getLogger("ws.reverse")

router = APIRouter(tags=["OneBot Reverse WebSocket"])


class ReverseWsClient:
    """单条反向 WS 连接，含自动重连。"""

    def __init__(self, url: str, app: OneBotApp, token: str = "") -> None:
        self.url = url
        self.app = app
        self.token = token
        self._task: asyncio.Task | None = None
        self._connected = False

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name=f"reverse-ws-{self.url}")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()

    async def _run(self) -> None:
        delay = 1.0
        while True:
            try:
                extra = {}
                if self.token:
                    # websockets >=14 用 additional_headers；<14 用 extra_headers
                    try:
                        major = int(websockets.__version__.split(".")[0])
                    except Exception:
                        major = 14
                    key = "additional_headers" if major >= 14 else "extra_headers"
                    extra[key] = {"Authorization": f"Bearer {self.token}"}
                async with websockets.connect(self.url, **extra) as ws:
                    self._connected = True
                    self.app.accounts.set_ws_ready(True)
                    delay = 1.0
                    logger.info("反向 WS 已连接: %s", self.url)
                    sid, queue = self.app.event_bus.subscribe()
                    try:
                        await asyncio.gather(
                            self._sender(ws, queue),
                            self._receiver(ws),
                        )
                    finally:
                        self.app.event_bus.unsubscribe(sid)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("反向 WS 连接失败 %s: %s", self.url, exc)
            finally:
                self._connected = False
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60.0)

    async def _sender(self, ws, queue) -> None:
        while True:
            event = await queue.get()
            await ws.send(json.dumps(event.to_dict(), ensure_ascii=False))

    async def _receiver(self, ws) -> None:
        async for text in ws:
            try:
                payload = json.loads(text)
            except Exception:
                continue
            result = await self.app.api.call(
                payload.get("action", ""), payload.get("params") or {}
            )
            if "echo" in payload:
                result["echo"] = payload["echo"]
            await ws.send(json.dumps(result, ensure_ascii=False))


class ReverseWsManager:
    """管理所有反向 WS 客户端，供主程序生命周期调用。"""

    def __init__(self, app: OneBotApp) -> None:
        self.app = app
        self.clients: list[ReverseWsClient] = []
        urls = app.settings.onebot.ws_reverse_urls
        for url in urls:
            self.clients.append(
                ReverseWsClient(url, app, token=app.settings.onebot.access_token)
            )

    async def start_all(self) -> None:
        for client in self.clients:
            await client.start()

    async def stop_all(self) -> None:
        for client in self.clients:
            await client.stop()
