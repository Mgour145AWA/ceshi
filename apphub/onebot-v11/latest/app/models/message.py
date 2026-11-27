"""OneBot v11 消息段与 CQ 码相互转换。

支持两种表示：
  - array 形式：[{"type":"text","data":{"text":"hi"}}, {"type":"at","data":{"qq":"123"}}]
  - CQ 码字符串：[CQ:at,qq=123] hi
"""
from __future__ import annotations

import json
from typing import Any, Iterable

from pydantic import BaseModel, Field


class MessageSegment(BaseModel):
    """单个消息段。type 为段类型，data 为段参数字典。"""

    type: str
    data: dict[str, Any] = Field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"type": self.type, "data": dict(self.data)}

    def to_cqcode(self) -> str:
        """序列化为 CQ 码。参数值按 OneBot v11 规则转义。"""
        if self.type == "text":
            return _escape_text(self.data.get("text", ""))
        parts = []
        for key, value in self.data.items():
            parts.append(f"{key}={_escape_cq(str(value))}")
        suffix = ",".join(parts)
        return f"[CQ:{self.type}{',' + suffix if suffix else ''}]"

    @staticmethod
    def text(text: str) -> "MessageSegment":
        return MessageSegment(type="text", data={"text": text})

    @staticmethod
    def at(qq: str | int) -> "MessageSegment":
        return MessageSegment(type="at", data={"qq": str(qq)})

    @staticmethod
    def image(file: str, **extra: Any) -> "MessageSegment":
        return MessageSegment(type="image", data={"file": file, **extra})

    @staticmethod
    def face(face_id: str | int) -> "MessageSegment":
        return MessageSegment(type="face", data={"id": str(face_id)})


class Message(list[MessageSegment]):
    """消息序列，列表语义，附带 CQ 码 / array 序列化能力。"""

    def to_array(self) -> list[dict[str, Any]]:
        return [seg.to_dict() for seg in self]

    def to_cqcode(self) -> str:
        return "".join(seg.to_cqcode() for seg in self)

    def to_plain_text(self) -> str:
        """仅提取 text 段文本，常用于日志与命令识别。"""
        return "".join(
            seg.data.get("text", "") for seg in self if seg.type == "text"
        )

    def __str__(self) -> str:  # pragma: no cover - 便于调试
        return self.to_cqcode()

    @classmethod
    def from_array(cls, raw: Iterable[dict[str, Any]]) -> "Message":
        msg = cls()
        for item in raw:
            msg.append(MessageSegment(type=item["type"], data=dict(item.get("data", {}))))
        return msg

    @classmethod
    def from_cqcode(cls, raw: str) -> "Message":
        return cls(_parse_cqcode(raw))


def _escape_text(text: str) -> str:
    """纯文本段只需转义 & [ ] 三个字符（& 优先）。"""
    return text.replace("&", "&amp;").replace("[", "&#91;").replace("]", "&#93;")


def _escape_cq(value: str) -> str:
    """CQ 码参数值转义：& -> &amp;, , -> &#44;, ] -> &#93;。"""
    return (
        value.replace("&", "&amp;")
        .replace(",", "&#44;")
        .replace("]", "&#93;")
    )


def _unescape(value: str) -> str:
    return (
        value.replace("&#44;", ",")
        .replace("&#91;", "[")
        .replace("&#93;", "]")
        .replace("&amp;", "&")
    )


def _parse_cqcode(raw: str) -> list[MessageSegment]:
    """解析 CQ 码字符串为消息段列表。语法错误的段退化为 text 段，避免整体失败。"""
    segments: list[MessageSegment] = []
    buffer: list[str] = []
    i = 0
    n = len(raw)
    while i < n:
        if raw.startswith("[CQ:", i):
            end = raw.find("]", i)
            if end == -1:
                buffer.append(raw[i:])
                break
            if buffer:
                segments.append(MessageSegment.text(_unescape("".join(buffer))))
                buffer.clear()
            body = raw[i + 4 : end]  # 去掉 "[CQ:" 与 "]"
            type_name, _, param_str = body.partition(",")
            data: dict[str, str] = {}
            if param_str:
                # 按未转义的逗号切分（转义逗号已是 &#44;，不会混进来）
                for pair in param_str.split(","):
                    k, sep, v = pair.partition("=")
                    if sep:
                        data[k] = _unescape(v)
            segments.append(MessageSegment(type=type_name, data=data))
            i = end + 1
        else:
            buffer.append(raw[i])
            i += 1
    if buffer:
        segments.append(MessageSegment.text(_unescape("".join(buffer))))
    return segments


def parse_message(raw: str | list[dict[str, Any]] | Message | None) -> Message:
    """统一入口：CQ 码字符串 / array / Message 统一解析为 Message。"""
    if raw is None:
        return Message()
    if isinstance(raw, Message):
        return raw
    if isinstance(raw, str):
        return Message.from_cqcode(raw)
    if isinstance(raw, list):
        return Message.from_array(raw)
    raise TypeError(f"不支持的消息类型: {type(raw)!r}")


def message_to_sendable(message: Message, as_cqcode: bool = False) -> str | list[dict[str, Any]]:
    """输出为协议适配器可接受的形式。"""
    return message.to_cqcode() if as_cqcode else message.to_array()


def dump_json(message: Message) -> str:
    return json.dumps(message.to_array(), ensure_ascii=False)
