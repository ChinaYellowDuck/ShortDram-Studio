"""视频 Provider：本地 Mock（FFmpeg Ken Burns）+ 远端厂商工厂。

模块拆分：
- `video_render.py`：ffmpeg 探测、Ken Burns 渲染、占位 MP4；
- `video_remote.py`：Seedance / Kling / MiniMax 远端适配；
- 本模块：零 Key 的 Mock 供应商 + 按配置构造的工厂函数。

Mock 的三层回退（保证任何环境都有可用产物或明确错误）：
1. 有 ffmpeg → 首帧图 + zoompan 渲染真实可播放 MP4；
2. 无 ffmpeg 且非 strict → 结构合法占位 MP4，并在 raw 标记 `placeholder=True`；
3. 无 ffmpeg 且 strict → 抛 `ProviderUnavailableError` 并给出可行动指引。
"""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.providers.base import ProviderUnavailableError, VideoProvider, VideoResult
from app.providers.media import make_png_bytes
from app.providers.video_remote import (
    DEFAULT_ARK_BASE,
    DEFAULT_KLING_BASE,
    DEFAULT_MINIMAX_BASE,
    KlingVideoProvider,
    MiniMaxVideoProvider,
    RemoteVideoProvider,
    SeedanceVideoProvider,
)
from app.providers.video_render import (
    ASPECT_SIZES,
    CAMERA_PRESETS,
    DEFAULT_CAMERA,
    KenBurnsOptions,
    ffmpeg_available,
    find_ffmpeg,
    make_placeholder_mp4,
    render_ken_burns,
)
from app.services.storage_service import StorageService, get_storage_service
from app.utils.logger import logger


class MockVideoProvider(VideoProvider):
    """零 Key 本地视频供应商：FFmpeg Ken Burns 优先，其次占位 MP4。"""

    name = "mock"
    requires_api_key = False

    def __init__(
        self,
        *args: Any,
        storage: StorageService | None = None,
        strict: bool = False,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.storage = storage or get_storage_service()
        self.strict = strict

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
        camera: str = DEFAULT_CAMERA,
        storage: StorageService | None = None,
    ) -> VideoResult:
        target = storage or self.storage
        frame_bytes = self._load_frame(target, first_frame_url, prompt, width, height)
        options = KenBurnsOptions(
            width=width, height=height, duration_ms=duration_ms, camera=camera
        )

        with tempfile.TemporaryDirectory(prefix="mockvideo_") as tmpdir:
            rendered = Path(tmpdir) / "kb.mp4"
            ok = render_ken_burns(frame_bytes, rendered, options=options)

            if ok:
                data = rendered.read_bytes()
                mode = "ffmpeg-ken-burns"
            elif self.strict:
                raise ProviderUnavailableError(
                    "本机未安装 ffmpeg，无法生成真实视频。"
                    "请执行 `pip install imageio-ffmpeg` 或安装 ffmpeg 到 PATH，"
                    "或在模型配置中改用真实视频供应商",
                    details={"provider": self.name, "missing": "ffmpeg"},
                )
            else:
                data = make_placeholder_mp4(width, height, duration_ms)
                mode = "placeholder-mp4"

        relative, url = target.save_bytes(
            data,
            f"video_{abs(hash(prompt)) % 100000}.mp4",
            category="mock/videos",
        )
        logger.info("Mock 生成视频 {}（{} 字节，模式 {}）", relative, len(data), mode)

        return VideoResult(
            file_url=url,
            relative_path=relative,
            duration_ms=duration_ms,
            width=width,
            height=height,
            model=f"mock-video-{mode}",
            raw={
                "provider": self.name,
                "mode": mode,
                "camera": camera,
                "placeholder": mode == "placeholder-mp4",
                "has_first_frame": bool(first_frame_url),
                "has_last_frame": bool(last_frame_url),
                "bytes": len(data),
            },
        )

    def _load_frame(
        self,
        storage: StorageService,
        first_frame_url: str | None,
        prompt: str,
        width: int,
        height: int,
    ) -> bytes:
        """取首帧图字节；缺失或不可读时按提示词生成占位图。"""
        if first_frame_url:
            try:
                return storage.read_bytes(first_frame_url)
            except Exception:  # noqa: BLE001  —— 远程/缺失文件都退回占位图
                logger.warning("首帧图不可读（{}），改用占位图", first_frame_url)
        return make_png_bytes(width, height, seed_text=prompt or "video")


def build_video_provider(
    provider: str,
    *,
    api_key: str | None,
    base_url: str | None = None,
    model_name: str | None = None,
    extra: dict[str, Any] | None = None,
    storage: StorageService | None = None,
    strict: bool = False,
) -> VideoProvider:
    """按供应商标识构造视频 Provider。"""
    key = (provider or "").strip().lower()

    if key in {"mock", ""}:
        return MockVideoProvider(
            api_key=api_key,
            base_url=base_url,
            model_name=model_name,
            extra=extra,
            storage=storage,
            strict=strict,
        )
    if key in {"seedance", "volcengine"}:
        instance = SeedanceVideoProvider(
            api_key=api_key, base_url=base_url, model_name=model_name, extra=extra
        )
        instance.name = "seedance"
        return instance
    if key == "kling":
        return KlingVideoProvider(
            api_key=api_key, base_url=base_url, model_name=model_name, extra=extra
        )
    if key == "minimax":
        return MiniMaxVideoProvider(
            api_key=api_key, base_url=base_url, model_name=model_name, extra=extra
        )

    raise ProviderUnavailableError(
        f"不支持的视频供应商：{provider}",
        details={"provider": provider, "supported": ["mock", "seedance", "kling", "minimax"]},
    )


__all__ = [
    "ASPECT_SIZES",
    "CAMERA_PRESETS",
    "DEFAULT_ARK_BASE",
    "DEFAULT_CAMERA",
    "DEFAULT_KLING_BASE",
    "DEFAULT_MINIMAX_BASE",
    "KenBurnsOptions",
    "KlingVideoProvider",
    "MiniMaxVideoProvider",
    "MockVideoProvider",
    "RemoteVideoProvider",
    "SeedanceVideoProvider",
    "build_video_provider",
    "ffmpeg_available",
    "find_ffmpeg",
    "make_placeholder_mp4",
    "render_ken_burns",
]
