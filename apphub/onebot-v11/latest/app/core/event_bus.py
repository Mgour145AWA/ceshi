"""内存事件总线：适配器事件 -> 所有订阅者（正向 WS / 反向 WS / WebUI）。

每个订阅者拿到一个独立 asyncio.Queue，互不阻塞；队列满时丢弃最旧事件，
避免慢消费者拖垮整个框架。
"""
from __future__ import annotations

import asyncio
from collections import deque
from typing import Awaitable, Callable

from app.models.event import BaseEvent

Subscriber = asyncio.Queue[BaseEvent]


class EventBus:
    """简单可靠内存总线，支持按事件类目过滤订阅。"""

    def __init__(self, max_queue: int = 512, history_size: int = 200) -> None:
        self._subs: dict[int, tuple[Subscriber, Callable[[BaseEvent], bool]]] = {}
        self._seq = 0
        self._max_queue = max_queue
        self.history: deque[dict] = deque(maxlen=history_size)

    def subscribe(
        self, event_filter: Callable[[BaseEvent], bool] | None = None
    ) -> tuple[int, Subscriber]:
        queue: Subscriber = asyncio.Queue(maxsize=self._max_queue)
        self._seq += 1
        sid = self._seq
        self._subs[sid] = (queue, event_filter or (lambda e: True))
        return sid, queue

    def unsubscribe(self, sid: int) -> None:
        self._subs.pop(sid, None)

    def publish(self, event: BaseEvent) -> None:
        """同步发布；内部对每个订阅者做非阻塞投递。"""
        payload = event.to_dict()
        self.history.append(payload)
        for queue, accept in list(self._subs.values()):
            if not accept(event):
                continue
            if queue.full():
                try:
                    queue.get_nowait()  # 丢弃最旧
                except asyncio.QueueEmpty:
                    pass
            queue.put_nowait(event)

    async def publish_async(self, event: BaseEvent) -> None:
        self.publish(event)

    def recent(self, limit: int = 50) -> list[dict]:
        return list(self.history)[-limit:]
