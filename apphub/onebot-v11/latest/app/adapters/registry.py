"""适配器注册表：按名称创建适配器实例，便于插件化扩展。"""
from __future__ import annotations

from typing import Any, Callable

from app.config import Settings

from .base import ProtocolAdapter
from .mock import MockAdapter
from .ntqq import NTQQAdapter
from .official_bot import OfficialBotAdapter

# name -> 工厂。第三方可通过 register_adapter 注入自己的实现。
_REGISTRY: dict[str, Callable[..., ProtocolAdapter]] = {
    "mock": MockAdapter,
    "official_bot": OfficialBotAdapter,
    "ntqq": NTQQAdapter,
}


def register_adapter(name: str, factory: Callable[..., ProtocolAdapter]) -> None:
    """插件化入口：注册自定义适配器。"""
    if name in _REGISTRY:
        raise ValueError(f"适配器名称已存在: {name}")
    _REGISTRY[name] = factory


def available_adapters() -> list[str]:
    return sorted(_REGISTRY)


def create_adapter(account_id: str, adapter_name: str, settings: Settings, **extra: Any) -> ProtocolAdapter:
    """根据配置创建适配器。凭据从 settings 注入，绝不在此硬编码。"""
    try:
        factory = _REGISTRY[adapter_name]
    except KeyError as exc:
        raise ValueError(
            f"未知适配器 {adapter_name!r}，可用: {available_adapters()}"
        ) from exc

    kwargs: dict[str, Any] = dict(extra)
    if adapter_name == "mock":
        kwargs.setdefault("heartbeat_interval", settings.onebot.heartbeat_interval)
        kwargs.setdefault("qq", extra.get("qq", ""))
    elif adapter_name == "official_bot":
        kwargs.setdefault("app_id", settings.adapter.official_app_id)
        kwargs.setdefault("app_secret", settings.adapter.official_app_secret)
    elif adapter_name == "ntqq":
        kwargs.setdefault("bot_qq", settings.adapter.ntqq_bot_qq)
    return factory(account_id, **kwargs)
