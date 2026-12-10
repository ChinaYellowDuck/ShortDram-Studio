"""多模态模型配置 Service。

要点：
- `api_key` 落库前必须 Fernet 加密（`enc:v1:` 前缀）；
- 所有读出到 API 的实例一律脱敏，绝不返回明文/密文；
- 同一 `category` 下至多一个 `is_default=True`；
- 内置 `mock` 供应商无需 API Key 即可工作。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProviderConfig
from app.services.exceptions import NotFoundError, ValidationError
from app.services.unit_of_work import unit_of_work
from app.utils.security import decrypt_secret, encrypt_secret, mask_secret

VALID_CATEGORIES: tuple[str, ...] = ("text", "image", "video", "audio")

# 内置供应商目录（前端下拉与初始化使用）
PROVIDER_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "provider": "mock",
        "label": "内置 Mock（零 Key 可用）",
        "categories": ["text", "image", "video", "audio"],
        "requires_api_key": False,
        "default_base_url": None,
        "description": (
            "本地占位实现，生成可解析的 PNG/WAV/MP4，用于无 Key 全链路体验与自动化测试。"
        ),
    },
    {
        "provider": "openai",
        "label": "OpenAI 兼容",
        "categories": ["text", "image", "audio"],
        "requires_api_key": True,
        "default_base_url": "https://api.openai.com/v1",
        "description": "OpenAI 兼容协议的对话、图片与 TTS 接口。",
    },
    {
        "provider": "anthropic",
        "label": "Anthropic",
        "categories": ["text"],
        "requires_api_key": True,
        "default_base_url": "https://api.anthropic.com",
        "description": "Claude 系列文本模型。",
    },
    {
        "provider": "deepseek",
        "label": "DeepSeek",
        "categories": ["text"],
        "requires_api_key": True,
        "default_base_url": "https://api.deepseek.com/v1",
        "description": "DeepSeek 对话模型（OpenAI 兼容协议）。",
    },
    {
        "provider": "qwen",
        "label": "通义千问",
        "categories": ["text"],
        "requires_api_key": True,
        "default_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "description": "阿里云通义千问（OpenAI 兼容协议）。",
    },
    {
        "provider": "volcengine",
        "label": "火山引擎即梦",
        "categories": ["image", "video"],
        "requires_api_key": True,
        "default_base_url": "https://ark.cn-beijing.volces.com/api/v3",
        "description": "火山引擎图片/视频生成（即梦、Seedance）。",
    },
    {
        "provider": "kling",
        "label": "可灵 Kling",
        "categories": ["video"],
        "requires_api_key": True,
        "default_base_url": "https://api.klingai.com",
        "description": "快手可灵视频生成协议。",
    },
    {
        "provider": "minimax",
        "label": "MiniMax",
        "categories": ["text", "video", "audio"],
        "requires_api_key": True,
        "default_base_url": "https://api.minimax.chat",
        "description": "MiniMax 文本、视频与语音合成。",
    },
    {
        "provider": "edge-tts",
        "label": "Edge TTS（免费）",
        "categories": ["audio"],
        "requires_api_key": False,
        "default_base_url": None,
        "description": "微软 Edge 免费 TTS 通道，无需 Key 即可配音。",
    },
)


class ProviderConfigService:
    """模型配置 CRUD 与校验。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- 查询 ----
    def list_configs(self, *, category: str | None = None) -> list[ProviderConfig]:
        stmt = select(ProviderConfig)
        if category is not None:
            self._validate_category(category)
            stmt = stmt.where(ProviderConfig.category == category)
        stmt = stmt.order_by(
            ProviderConfig.category.asc(),
            ProviderConfig.is_default.desc(),
            ProviderConfig.created_at.asc(),
        )
        return list(self.db.scalars(stmt).all())

    def get_config(self, config_id: str) -> ProviderConfig:
        config = self.db.get(ProviderConfig, config_id)
        if config is None:
            raise NotFoundError(f"模型配置不存在：{config_id}")
        return config

    def get_default(self, category: str) -> ProviderConfig | None:
        """取某类别默认配置；缺省时回退到 mock。"""
        self._validate_category(category)
        config = self.db.scalar(
            select(ProviderConfig)
            .where(
                ProviderConfig.category == category,
                ProviderConfig.is_default.is_(True),
                ProviderConfig.enabled.is_(True),
            )
            .limit(1)
        )
        if config is not None:
            return config
        return self.db.scalar(
            select(ProviderConfig)
            .where(
                ProviderConfig.category == category,
                ProviderConfig.provider == "mock",
                ProviderConfig.enabled.is_(True),
            )
            .limit(1)
        )

    def resolve_api_key(self, config: ProviderConfig) -> str | None:
        """供 Provider 适配层使用的解密后明文 Key（不对外暴露）。"""
        if not config.api_key:
            return None
        return decrypt_secret(config.api_key)

    @staticmethod
    def resolve_api_key_static(config: ProviderConfig) -> str | None:
        """无实例场景（如 ProviderRegistry）使用的 Key 解密入口。"""
        if not getattr(config, "api_key", None):
            return None
        return decrypt_secret(config.api_key)

    @staticmethod
    def to_read_payload(config: ProviderConfig) -> dict[str, Any]:
        """把 ORM 对象转成脱敏后的响应字典。"""
        plain = decrypt_secret(config.api_key) if config.api_key else None
        return {
            "id": config.id,
            "name": config.name,
            "category": config.category,
            "provider": config.provider,
            "model_name": config.model_name,
            "base_url": config.base_url,
            "api_key_masked": mask_secret(plain) if plain else "",
            "has_api_key": bool(config.api_key),
            "is_default": config.is_default,
            "enabled": config.enabled,
            "extra": dict(config.extra or {}),
            "created_at": config.created_at,
            "updated_at": config.updated_at,
        }

    # ---- 写入 ----
    def create_config(
        self,
        *,
        name: str,
        category: str,
        provider: str = "mock",
        model_name: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        is_default: bool = False,
        enabled: bool = True,
        extra: dict[str, Any] | None = None,
    ) -> ProviderConfig:
        self._validate_category(category)
        name = (name or "").strip()
        provider = (provider or "").strip()
        if not name:
            raise ValidationError("配置名称不能为空")
        if not provider:
            raise ValidationError("供应商标识不能为空")

        with unit_of_work(self.db):
            if is_default:
                self._clear_default(category)
            config = ProviderConfig(
                name=name,
                category=category,
                provider=provider,
                model_name=model_name,
                base_url=base_url,
                api_key=encrypt_secret(api_key) if api_key else None,
                is_default=is_default,
                enabled=enabled,
                extra=dict(extra or {}),
            )
            self.db.add(config)
            self.db.flush()
        self.db.refresh(config)
        return config

    def update_config(self, config_id: str, changes: dict[str, Any]) -> ProviderConfig:
        config = self.get_config(config_id)
        payload = dict(changes)

        new_category = payload.get("category")
        if new_category is not None:
            self._validate_category(new_category)

        raw_key = payload.pop("api_key", "MISSING")
        make_default = payload.get("is_default")
        new_category = new_category or config.category

        with unit_of_work(self.db):
            for field, value in payload.items():
                if value is None and field not in {"base_url", "model_name"}:
                    continue
                setattr(config, field, value)
            if raw_key != "MISSING":
                config.api_key = encrypt_secret(raw_key) if raw_key else None
            if make_default is True:
                self._clear_default(new_category, exclude_id=config.id)
                config.is_default = True
            self.db.flush()
        self.db.refresh(config)
        return config

    def set_default(self, config_id: str) -> ProviderConfig:
        config = self.get_config(config_id)
        with unit_of_work(self.db):
            self._clear_default(config.category, exclude_id=config.id)
            config.is_default = True
            config.enabled = True
            self.db.flush()
        self.db.refresh(config)
        return config

    def delete_config(self, config_id: str) -> None:
        config = self.get_config(config_id)
        if config.provider == "mock" and config.is_default:
            raise ValidationError("内置 mock 默认配置不可删除，请先切换默认供应商")
        with unit_of_work(self.db):
            self.db.delete(config)
            self.db.flush()

    def ensure_mock_defaults(self) -> list[ProviderConfig]:
        """确保 text/image/video/audio 四类模型均存在可用的 mock 默认配置。"""
        created: list[ProviderConfig] = []
        labels = {
            "text": "Mock 文本模型",
            "image": "Mock 图片模型",
            "video": "Mock 视频模型",
            "audio": "Mock 音频模型",
        }
        for category in VALID_CATEGORIES:
            existing = self.db.scalar(
                select(ProviderConfig).where(
                    ProviderConfig.category == category,
                    ProviderConfig.provider == "mock",
                )
            )
            if existing is not None:
                continue
            created.append(
                self.create_config(
                    name=labels[category],
                    category=category,
                    provider="mock",
                    model_name="mock-v1",
                    is_default=True,
                    enabled=True,
                    extra={"builtin": True},
                )
            )
        return created

    # ---- 内部 ----
    def _clear_default(self, category: str, *, exclude_id: str | None = None) -> None:
        stmt = select(ProviderConfig).where(
            ProviderConfig.category == category,
            ProviderConfig.is_default.is_(True),
        )
        for existing in self.db.scalars(stmt).all():
            if existing.id != exclude_id:
                existing.is_default = False

    @staticmethod
    def _validate_category(category: str) -> None:
        if category not in VALID_CATEGORIES:
            raise ValidationError(
                f"不支持的模型类别：{category}",
                details={"allowed": list(VALID_CATEGORIES)},
            )


__all__ = ["PROVIDER_CATALOG", "VALID_CATEGORIES", "ProviderConfigService"]
