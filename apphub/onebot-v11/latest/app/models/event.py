"""OneBot v11 事件模型：消息事件 / 通知事件 / 请求事件 / 元事件。"""
from __future__ import annotations

import time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .message import Message, parse_message


class BaseEvent(BaseModel):
    """事件公共字段。time 为秒级时间戳，self_id 为机器人账号。"""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    time: int = Field(default_factory=lambda: int(time.time()))
    self_id: str = "0"
    post_type: str
    subtype: str = ""

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()

    @property
    def event_name(self) -> str:
        """便于订阅的类目名，如 message.private、notice、meta.heartbeat。"""
        return self.post_type


class MessageEvent(BaseEvent):
    post_type: Literal["message"] = "message"
    message_type: Literal["private", "group"] = "private"
    sub_type: str = "friend"
    user_id: str = "0"
    group_id: str = "0"
    message_id: int = 0
    raw_message: str = ""
    message: Message = Field(default_factory=Message)
    sender: dict[str, Any] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        # 保证 message 与 raw_message 一致：显式 message 优先，否则从 raw_message 解析
        if not self.message and self.raw_message:
            self.message = parse_message(self.raw_message)
        if not self.raw_message and self.message:
            self.raw_message = self.message.to_cqcode()

    def to_dict(self) -> dict[str, Any]:
        d = self.model_dump()
        msg = d.get("message")
        if isinstance(msg, Message):
            d["message"] = msg.to_array()
        return d

    @property
    def event_name(self) -> str:
        return f"message.{self.message_type}"


class NoticeEvent(BaseEvent):
    post_type: Literal["notice"] = "notice"
    notice_type: str = "group_upload"
    user_id: str = "0"
    group_id: str = "0"
    message: str = ""  # 框架扩展字段：用于承载掉线/扫码/切换提醒的可读说明
    level: str = "info"  # 框架扩展字段：info / warning / error


class RequestEvent(BaseEvent):
    post_type: Literal["request"] = "request"
    request_type: str = "friend"
    user_id: str = "0"
    comment: str = ""
    flag: str = ""


class MetaEvent(BaseEvent):
    post_type: Literal["meta_event"] = "meta_event"
    meta_event_type: Literal["heartbeat", "lifecycle"] = "heartbeat"
    status: dict[str, Any] = Field(default_factory=dict)
    interval: int = 5000

    @property
    def event_name(self) -> str:
        return f"meta.{self.meta_event_type}"


def build_event(payload: dict[str, Any]) -> BaseEvent:
    """根据 post_type 将原始字典还原为具体事件对象。"""
    post_type = payload.get("post_type")
    if post_type == "message":
        return MessageEvent(**payload)
    if post_type == "notice":
        return NoticeEvent(**payload)
    if post_type == "request":
        return RequestEvent(**payload)
    if post_type == "meta_event":
        return MetaEvent(**payload)
    raise ValueError(f"未知事件类型: {post_type!r}")
