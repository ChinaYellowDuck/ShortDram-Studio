"""多模态供应商统一抽象层。

设计原则：
- 每个 Provider 只负责「把参数变成产物」，不碰数据库、不碰 FastAPI；
- 产物统一为 `*Result` dataclass，由 Executor 负责落库（NodeTake）；
- 媒体文件由 Provider 写盘到 `StorageService`，结果里只回传访问 URL；
- 所有 Provider 必须实现 `MockProvider` 同款接口，保证无 Key 可全链路跑通。
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from app.services.exceptions import UpstreamError

# ================================================================ 结果对象


@dataclass(slots=True)
class TextResult:
    """文本生成结果。"""

    text: str
    model: str = ""
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ImageResult:
    """图片生成结果。"""

    file_url: str
    relative_path: str
    width: int
    height: int
    model: str = ""
    thumbnail_url: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class AudioResult:
    """音频（TTS）生成结果。"""

    file_url: str
    relative_path: str
    duration_ms: int
    sample_rate: int = 24000
    voice: str = ""
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class VideoResult:
    """视频生成结果（M4 由 VideoProvider 使用，此处预留契约）。"""

    file_url: str
    relative_path: str
    duration_ms: int
    width: int
    height: int
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ShotSpec:
    """结构化分镜（ScriptExecutor 的输出单元）。

    v1.1-2 起新增 `characters` / `scene`，用于分镜首帧自动匹配画布上已有的
    人物 / 场景定妆图并自动连线 `ref_images`；旧数据缺省为空列表 / 空字符串，
    保证 `to_dict()` 向后兼容。
    """

    shot_no: int
    size: str = "中景"
    movement: str = "固定"
    visual: str = ""
    dialogue: str = ""
    duration_ms: int = 3000
    characters: list[str] = field(default_factory=list)
    scene: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "shot_no": self.shot_no,
            "size": self.size,
            "movement": self.movement,
            "visual": self.visual,
            "dialogue": self.dialogue,
            "duration_ms": self.duration_ms,
            "characters": list(self.characters),
            "scene": self.scene,
        }


@dataclass(slots=True)
class PromptAssetSpec:
    """从剧本/小说提炼出的一个提示词条目（人物或场景/道具）。

    `asset_type` 取值与 `assets.asset_type` 对齐：
    - `character`：人物定妆；`scene` / `prop`：场景与道具。
    """

    name: str
    asset_type: str = "character"
    description: str = ""
    visual_anchor: str = ""
    prompt: str = ""
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "asset_type": self.asset_type,
            "description": self.description,
            "visual_anchor": self.visual_anchor,
            "prompt": self.prompt,
            "tags": list(self.tags),
        }


@dataclass(slots=True)
class PromptExtractionResult:
    """`extract_prompts` 的结果：结构化条目列表 + 可读摘要。"""

    items: list[PromptAssetSpec] = field(default_factory=list)
    summary: str = ""
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ScriptResult:
    """脚本生成结果：摘要 + 结构化分镜列表。"""

    synopsis: str
    shots: list[ShotSpec]
    model: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


# ================================================================ 异常

class ProviderUnavailableError(UpstreamError):
    """供应商不可用（缺 Key / 缺依赖 / 配置不全）。"""

    code = "provider_unavailable"


class ProviderNotSupportedError(UpstreamError):
    """该供应商不支持当前类别/能力。"""

    code = "provider_unsupported"


# ================================================================ 抽象基类


class BaseProvider:
    """所有 Provider 的公共基类（提供配置与 Key 校验，本身不定义抽象能力）。

    具体的抽象方法由 `TextProvider` / `ImageProvider` / `AudioProvider` /
    `VideoProvider` 各自声明。
    """

    #: 供应商标识（与 provider_configs.provider 对应）
    name: str = "base"
    #: 是否需要 API Key
    requires_api_key: bool = True

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model_name: str | None = None,
        extra: dict[str, Any] | None = None,
        timeout: float = 60.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = (base_url or "").rstrip("/")
        self.model_name = model_name
        self.extra = extra or {}
        self.timeout = timeout

    def _require_key(self) -> str:
        """需要 Key 的供应商在缺 Key 时给出明确错误。"""
        if not self.api_key:
            raise ProviderUnavailableError(
                f"供应商 {self.name} 需要 API Key，但未配置",
                details={"provider": self.name},
            )
        return self.api_key

    def __repr__(self) -> str:  # pragma: no cover
        return f"<{type(self).__name__} provider={self.name} model={self.model_name}>"


class TextProvider(BaseProvider):
    """文本 / LLM 供应商。"""

    @abstractmethod
    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> TextResult:
        """给定提示词返回文本结果。"""

    @abstractmethod
    def script(
        self,
        story: str,
        *,
        shot_count: int = 4,
        style: str = "悬疑反转短剧",
    ) -> ScriptResult:
        """把故事梗概拆解为结构化分镜。"""

    def novel_to_script(
        self,
        novel: str,
        *,
        style: str = "悬疑反转短剧",
        episode_count: int = 1,
        target_duration_sec: int = 90,
    ) -> TextResult:
        """把小说原文改编为标准短剧剧本（场次头 / 人物 / 动作 / 对白 / 反转）。

        默认实现回退到 `complete()`：具体供应商可覆盖为专用编剧提示词。
        """
        prompt = (
            f"请把以下小说原文改编为 {episode_count} 集、每集约 "
            f"{target_duration_sec} 秒的{style}短剧剧本。"
            "要求：标准场次头（场景 / 时间 / 人物）、画面动作、对白、情绪与反转卡点。\n\n"
            f"小说原文：\n{novel}"
        )
        return self.complete(
            prompt,
            system="你是一名资深短剧编剧，擅长把小说改编成节奏紧凑、反转有力的短剧剧本。",
            max_tokens=4096,
        )

    def extract_prompts(
        self,
        script: str,
        *,
        kind: Literal["character", "asset"] = "character",
        style: str = "",
    ) -> PromptExtractionResult:
        """从剧本/小说中提炼人物或资产提示词（结构化列表）。

        默认实现返回空结果，由具体供应商（LLM / Mock）覆盖。
        """
        return PromptExtractionResult(items=[], summary="", model="", raw={"kind": kind})


class ImageProvider(BaseProvider):
    """图片生成供应商。"""

    @abstractmethod
    def generate_image(
        self,
        prompt: str,
        *,
        reference_urls: Sequence[str] = (),
        width: int = 1024,
        height: int = 1024,
        negative_prompt: str | None = None,
        seed: int | None = None,
    ) -> ImageResult:
        """文生图 / 图生图。"""


class AudioProvider(BaseProvider):
    """音频 / TTS 供应商。"""

    @abstractmethod
    def synthesize(
        self,
        text: str,
        *,
        voice: str = "default",
        emotion: str = "平静",
        rate: float = 1.0,
    ) -> AudioResult:
        """文本转语音。"""


class VideoProvider(BaseProvider):
    """视频生成供应商（M4 实现具体适配器）。"""

    @abstractmethod
    def generate_video(
        self,
        prompt: str,
        *,
        first_frame_url: str | None = None,
        last_frame_url: str | None = None,
        reference_urls: Sequence[str] = (),
        duration_ms: int = 5000,
        width: int = 720,
        height: int = 1280,
        camera: str = "推镜",
        storage: Any = None,
    ) -> VideoResult:
        """图生视频 / 首尾帧生视频。"""


__all__ = [
    "AudioProvider",
    "AudioResult",
    "BaseProvider",
    "ImageProvider",
    "ImageResult",
    "PromptAssetSpec",
    "PromptExtractionResult",
    "ProviderNotSupportedError",
    "ProviderUnavailableError",
    "ScriptResult",
    "ShotSpec",
    "TextProvider",
    "TextResult",
    "VideoProvider",
    "VideoResult",
]
