"""Provider 注册表：把 `ProviderConfig` 解析成可用实例。

职责边界：
- 从数据库读默认配置（按 category），解密 API Key；
- 按 `(category, provider)` 选择适配器；
- 供应商不可用（缺 Key / 缺依赖）时抛出领域异常，由上层转 HTTP 或记入 Job 错误。

注意：为便于测试，`resolve_*` 都允许直接传入一个显式 `ProviderConfig`。
"""

from __future__ import annotations

from typing import Any

from app.models import ProviderConfig
from app.providers.audio import build_audio_provider
from app.providers.base import (
    AudioProvider,
    ImageProvider,
    ProviderUnavailableError,
    TextProvider,
    VideoProvider,
)
from app.providers.image import build_image_provider
from app.providers.llm import build_llm_provider
from app.providers.mock import MockAudioProvider, MockImageProvider, MockTextProvider
from app.providers.video import build_video_provider
from app.services.provider_config_service import ProviderConfigService
from app.services.storage_service import StorageService, get_storage_service
from app.utils.logger import logger
from sqlalchemy.orm import Session


def _config_kwargs(config: ProviderConfig | None) -> dict[str, Any]:
    """把 ProviderConfig 拆成构建适配器所需的 kwargs（含 Key 解密）。"""
    if config is None:
        return {
            "api_key": None,
            "base_url": None,
            "model_name": None,
            "extra": {},
        }
    api_key = ProviderConfigService.resolve_api_key_static(config)
    return {
        "api_key": api_key,
        "base_url": config.base_url,
        "model_name": config.model_name,
        "extra": dict(config.extra or {}),
    }


class ProviderRegistry:
    """按类别解析供应商实例。"""

    def __init__(self, db: Session | None = None, storage: StorageService | None = None) -> None:
        self.db = db
        self.storage = storage or get_storage_service()

    # ------------------------------------------------------------ 配置获取
    def resolve_config(self, category: str) -> ProviderConfig | None:
        """取该类别默认配置；无配置时返回 None（上层回退 mock）。"""
        if self.db is None:
            return None
        service = ProviderConfigService(self.db)
        config = service.get_default(category)
        if config is None:
            logger.warning("类别 {} 无默认模型配置，回退内置 mock", category)
        return config

    # ------------------------------------------------------------ 文本
    def text_provider(self, config: ProviderConfig | None = None) -> TextProvider:
        """解析文本供应商（未配置时回退 mock）。"""
        config = config if config is not None else self.resolve_config("text")
        if config is None or config.provider == "mock":
            kwargs = _config_kwargs(config)
            return MockTextProvider(
                api_key=kwargs["api_key"],
                base_url=kwargs["base_url"],
                model_name=kwargs["model_name"],
                extra=kwargs["extra"],
            )
        kwargs = _config_kwargs(config)
        return build_llm_provider(config.provider, **kwargs)

    # ------------------------------------------------------------ 图片
    def image_provider(self, config: ProviderConfig | None = None) -> ImageProvider:
        """解析图片供应商（未配置时回退 mock）。"""
        config = config if config is not None else self.resolve_config("image")
        if config is None or config.provider == "mock":
            kwargs = _config_kwargs(config)
            return MockImageProvider(storage=self.storage, **kwargs)
        kwargs = _config_kwargs(config)
        return build_image_provider(config.provider, storage=self.storage, **kwargs)

    # ------------------------------------------------------------ 音频
    def audio_provider(self, config: ProviderConfig | None = None) -> AudioProvider:
        """解析音频供应商（未配置时回退 mock）。"""
        config = config if config is not None else self.resolve_config("audio")
        if config is None or config.provider == "mock":
            kwargs = _config_kwargs(config)
            return MockAudioProvider(storage=self.storage, **kwargs)
        kwargs = _config_kwargs(config)
        return build_audio_provider(config.provider, storage=self.storage, **kwargs)

    # ------------------------------------------------------------ 视频
    def video_provider(self, config: ProviderConfig | None = None) -> VideoProvider:
        """解析视频供应商（未配置时回退 mock → FFmpeg Ken Burns）。"""
        config = config if config is not None else self.resolve_config("video")
        kwargs = _config_kwargs(config)
        provider_name = "mock" if config is None else config.provider
        return build_video_provider(
            provider_name, storage=self.storage, **kwargs
        )

    # ------------------------------------------------------------ 校验
    def assert_ready(self, category: str) -> None:
        """确认该类别存在可用配置（供前端「运行前检查」使用）。"""
        config = self.resolve_config(category)
        if config is None:
            raise ProviderUnavailableError(
                f"类别 {category} 未配置任何模型，请在「模型配置」中初始化 mock 默认配置",
                details={"category": category},
            )


def get_registry(db: Session) -> ProviderRegistry:
    """便捷工厂。"""
    return ProviderRegistry(db)


__all__ = ["ProviderRegistry", "get_registry"]
