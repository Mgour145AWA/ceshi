"""全局配置：支持 YAML 配置文件 + 环境变量（ONEBOT_ 前缀），环境变量优先级更高。

设计目标：Docker 场景中所有凭据都可通过环境变量注入，仓库中不留任何真实 QQ 凭据。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class OneBotSettings(BaseModel):
    """OneBot 协议层通用配置。"""

    access_token: str = ""  # 鉴权令牌，务必通过环境变量 ONEBOT_ONEBOT__ACCESS_TOKEN 注入
    heartbeat_interval: int = 5000  # 心跳间隔（毫秒），元事件 heartbeat
    http_post_urls: list[str] = Field(default_factory=list)  # 可选 HTTP POST 上报地址
    ws_reverse_urls: list[str] = Field(default_factory=list)  # 反向 WS 连接地址（可多个）


class AdapterSettings(BaseModel):
    """适配器相关配置。凭据字段全部留空占位，由环境变量覆盖。"""

    default: str = "mock"  # 默认适配器：mock / official_bot / ntqq
    official_app_id: str = ""  # 官方 Bot APPID，占位；用 ONEBOT_ADAPTER__OFFICIAL_APP_ID 注入
    official_app_secret: str = ""  # 官方 Bot Secret，占位；用 ONEBOT_ADAPTER__OFFICIAL_APP_SECRET 注入
    ntqq_bot_qq: str = ""  # NTQQ 适配器目标 QQ，占位，仅接口预留


class AccountSettings(BaseModel):
    """单个账号运行时配置。"""

    account_id: str  # 账号标识（可为占位名，如 "primary"），非凭据
    enabled: bool = True
    role: Literal["active", "standby"] = "active"  # active=主用，standby=热备
    adapter: str = "mock"  # 该账号使用的适配器类型
    priority: int = 100  # 热备切换优先级，数值越小越优先
    # 凭据占位：真实 QQ 号 / 登录票据只允许通过环境变量或外部配置注入
    qq: str = ""


class Settings(BaseSettings):
    """应用配置。环境变量前缀 ONEBOT_，嵌套字段用双下划线分隔。

    例：
      ONEBOT_HOST=0.0.0.0
      ONEBOT_ONEBOT__ACCESS_TOKEN=my-token
      ONEBOT_ADAPTER__OFFICIAL_APP_SECRET=xxxx
    """

    model_config = SettingsConfigDict(
        env_prefix="ONEBOT_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    host: str = "0.0.0.0"
    port: int = 3000
    log_level: str = "INFO"
    config_file: str = "config/config.yaml"
    data_dir: str = "data"
    # WebUI 端口与 HTTP API 共用一个 FastAPI 进程，webui 挂载在 /webui
    webui_enabled: bool = True

    onebot: OneBotSettings = Field(default_factory=OneBotSettings)
    adapter: AdapterSettings = Field(default_factory=AdapterSettings)
    accounts: list[AccountSettings] = Field(
        default_factory=lambda: [
            AccountSettings(account_id="primary", adapter="mock", role="active")
        ]
    )

    def summary(self) -> dict:
        """返回脱敏后的配置摘要，供 WebUI / get_version_info 使用。"""
        return {
            "host": self.host,
            "port": self.port,
            "log_level": self.log_level,
            "webui_enabled": self.webui_enabled,
            "onebot": {
                "heartbeat_interval": self.onebot.heartbeat_interval,
                "access_token_set": bool(self.onebot.access_token),
                "http_post_urls": self.onebot.http_post_urls,
            },
            "adapter": {
                "default": self.adapter.default,
                "official_app_id_set": bool(self.adapter.official_app_id),
                "official_app_secret_set": bool(self.adapter.official_app_secret),
            },
            "accounts": [
                {
                    "account_id": a.account_id,
                    "enabled": a.enabled,
                    "role": a.role,
                    "adapter": a.adapter,
                    "priority": a.priority,
                    "qq_set": bool(a.qq),
                }
                for a in self.accounts
            ],
        }


def load_settings(config_file: str | None = None) -> Settings:
    """先读取 YAML 作为底座，再由环境变量覆盖。

    YAML 不存在时完全使用默认值 + 环境变量，保证容器开箱即用。
    """
    path = Path(config_file or os.getenv("ONEBOT_CONFIG_FILE", "config/config.yaml"))
    yaml_data = {}
    if path.is_file():
        with path.open("r", encoding="utf-8") as fh:
            yaml_data = yaml.safe_load(fh) or {}
    # model_validate 会应用默认值；环境变量由 BaseSettings 在初始化时覆盖
    base = Settings(**yaml_data)
    return base


settings = load_settings()
