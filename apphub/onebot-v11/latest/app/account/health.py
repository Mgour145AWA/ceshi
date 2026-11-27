"""分层在线判据。

核心观点（源自第三方协议端常见痛点）：
  「进程活着 / HTTP 端口通 / WS 通道通」都不等于 QQ 真正登录在线。
  get_status 里的 online:true 若只看进程存活，就是「假在线 / 脑死亡」。

本模块定义四层判据，只有全部满足才判定为真正的 online：
  L1 进程层   process   进程/任务在运行
  L2 HTTP 层  http      HTTP API 可响应
  L3 WS 层    ws        事件通道（正向/反向 WS 至少一条可用或已连接）
  L4 协议层   protocol  适配器 get_status().protocol_online == True
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.adapters.base import AccountStatus


@dataclass
class LayeredHealth:
    account_id: str
    process: bool = False
    http: bool = False
    ws: bool = False
    protocol: bool = False
    logged_in: bool = False
    qrcode_required: bool = False
    detail: str = ""

    @property
    def online(self) -> bool:
        """严格在线：四层全部为真，杜绝 online:true 假在线。"""
        return all(
            (self.process, self.http, self.ws, self.protocol, self.logged_in)
        )

    @property
    def level(self) -> str:
        """返回最薄弱的一层名称，便于快速对号入座排查。"""
        for name in ("process", "http", "ws", "protocol", "logged_in"):
            if not getattr(self, name):
                return name
        return "all"

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["online"] = self.online
        d["level"] = self.level
        return d

    @classmethod
    def from_status(
        cls,
        account_id: str,
        status: AccountStatus,
        *,
        process: bool,
        http: bool,
        ws: bool,
    ) -> "LayeredHealth":
        return cls(
            account_id=account_id,
            process=process,
            http=http,
            ws=ws,
            protocol=status.protocol_online,
            logged_in=status.logged_in,
            qrcode_required=status.qrcode_required,
            detail=status.detail,
        )
