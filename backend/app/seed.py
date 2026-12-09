"""内置数据初始化（四类 mock 模型配置）。

在应用启动时调用，保证「零 Key、零配置」也能直接体验全链路。
"""

from __future__ import annotations

from loguru import logger
from sqlalchemy.orm import Session

from app.database import session_scope
from app.services.provider_config_service import ProviderConfigService


def seed_mock_providers() -> int:
    """确保 text/image/video/audio 四类均存在 mock 默认配置，返回新建数量。"""
    with session_scope() as db:
        created = ProviderConfigService(db).ensure_mock_defaults()
        count = len(created)
    if count:
        logger.info("已初始化 {} 条内置 mock 模型配置", count)
    return count


def seed_all(db: Session | None = None) -> int:
    """统一入口：后续可扩展内置工作流模板等。"""
    if db is not None:
        return len(ProviderConfigService(db).ensure_mock_defaults())
    return seed_mock_providers()


__all__ = ["seed_all", "seed_mock_providers"]
