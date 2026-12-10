"""音频供应商适配器：OpenAI TTS + Edge TTS（免费）。

- OpenAI TTS：`POST {base}/audio/speech`，返回二进制音频（默认 mp3）并落盘；
- Edge TTS：调用 `edge_tts` 库（可选依赖），未安装时抛出明确的
  `ProviderUnavailableError`，提示改用内置 mock 或 OpenAI TTS。

两种适配器都使用 `wav_duration_ms_from_path`（WAV）或按字节率估算（mp3）
给出 **精确/可用的 duration_ms**，供前端时间线与后续导出使用。
"""

from __future__ import annotations

import asyncio
import io
from typing import Any

import httpx
from app.providers.base import (
    AudioProvider,
    AudioResult,
    ProviderUnavailableError,
)
from app.providers.media import wav_duration_ms
from app.services.exceptions import UpstreamError
from app.services.storage_service import StorageService, get_storage_service
from app.utils.logger import logger

DEFAULT_AUDIO_BASE = "https://api.openai.com/v1"

#: OpenAI TTS 常用音色
OPENAI_VOICES: tuple[str, ...] = (
    "alloy",
    "echo",
    "fable",
    "onyx",
    "nova",
    "shimmer",
)

#: Edge TTS 中文常用音色
EDGE_VOICES: tuple[str, ...] = (
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-YunyangNeural",
    "zh-CN-XiaoyiNeural",
)


def _estimate_mp3_duration_ms(payload: bytes, bitrate_kbps: int = 128) -> int:
    """按 CBR 比特率估算 mp3 时长（字节数 / 比特率）。"""
    if not payload:
        return 0
    bytes_per_second = max(1, bitrate_kbps * 1000 // 8)
    return int(round(len(payload) * 1000 / bytes_per_second))


def _normalize_voice(voice: str, pool: tuple[str, ...], fallback: str) -> str:
    if not voice or voice == "default":
        return fallback
    return voice if voice in pool else fallback


class OpenAIAudioProvider(AudioProvider):
    """OpenAI TTS（`/audio/speech`）。"""

    name = "openai"

    def __init__(self, *args, storage: StorageService | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.storage = storage or get_storage_service()

    def _endpoint(self) -> str:
        base = self.base_url or DEFAULT_AUDIO_BASE
        return f"{base}/audio/speech"

    def synthesize(
        self,
        text: str,
        *,
        voice: str = "default",
        emotion: str = "平静",
        rate: float = 1.0,
    ) -> AudioResult:
        api_key = self._require_key()
        if not text.strip():
            raise ProviderUnavailableError("待合成文本为空")

        response_format = str(self.extra.get("format") or "mp3")
        payload: dict[str, Any] = {
            "model": self.model_name or "tts-1",
            "input": text,
            "voice": _normalize_voice(voice, OPENAI_VOICES, "alloy"),
            "response_format": response_format,
        }
        # OpenAI TTS 的 speed 范围 0.25 - 4.0
        payload["speed"] = max(0.25, min(4.0, float(rate)))

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                response = client.post(self._endpoint(), headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise UpstreamError(
                f"{self.name} TTS 接口网络失败：{exc}", details={"provider": self.name}
            ) from exc

        if response.status_code >= 400:
            raise UpstreamError(
                f"{self.name} TTS 接口失败（HTTP {response.status_code}）",
                details={
                    "provider": self.name,
                    "status": response.status_code,
                    "body": response.text[:400],
                },
            )

        audio_bytes = response.content
        if not audio_bytes:
            raise UpstreamError(
                f"{self.name} TTS 返回空音频", details={"provider": self.name}
            )

        relative, url = self.storage.save_bytes(
            audio_bytes,
            f"openai_tts_{abs(hash(text[:24])) % 100000}.{response_format}",
            category="providers/audio",
        )

        if response_format == "wav":
            duration_ms = wav_duration_ms(audio_bytes)
        else:
            duration_ms = _estimate_mp3_duration_ms(
                audio_bytes, int(self.extra.get("bitrate_kbps", 128))
            )

        logger.info("{} 合成音频 {} ({} ms)", self.name, relative, duration_ms)
        return AudioResult(
            file_url=url,
            relative_path=relative,
            duration_ms=duration_ms,
            sample_rate=int(self.extra.get("sample_rate", 24000)),
            voice=str(payload["voice"]),
            model=self.model_name or "tts-1",
            raw={"provider": self.name, "format": response_format, "emotion": emotion},
        )


class EdgeTTSAudioProvider(AudioProvider):
    """微软 Edge TTS（免费，无需 Key）。

    依赖可选包 `edge-tts`；未安装时给出可行动的报错，引导使用 mock 或 OpenAI TTS。
    """

    name = "edge-tts"
    requires_api_key = False

    def __init__(self, *args, storage: StorageService | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.storage = storage or get_storage_service()

    def synthesize(
        self,
        text: str,
        *,
        voice: str = "default",
        emotion: str = "平静",
        rate: float = 1.0,
    ) -> AudioResult:
        if not text.strip():
            raise ProviderUnavailableError("待合成文本为空")

        try:
            import edge_tts  # noqa: PLC0415  —— 可选依赖，延迟导入
        except ImportError as exc:
            raise ProviderUnavailableError(
                "未安装 edge-tts，请执行 `pip install edge-tts`，"
                "或改用内置 mock / OpenAI TTS 供应商",
                details={"provider": self.name, "missing": "edge-tts"},
            ) from exc

        resolved_voice = _normalize_voice(voice, EDGE_VOICES, "zh-CN-XiaoxiaoNeural")
        # edge-tts 的 rate 形如 "+10%" / "-5%"
        percent = int(round((float(rate) - 1.0) * 100))
        rate_arg = f"{percent:+d}%"

        async def _run() -> bytes:
            communicate = edge_tts.Communicate(text, resolved_voice, rate=rate_arg)
            buffer = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    buffer.write(chunk["data"])
            return buffer.getvalue()

        try:
            audio_bytes = asyncio.run(_run())
        except Exception as exc:  # noqa: BLE001  —— 第三方库异常类型不稳定
            raise UpstreamError(
                f"Edge TTS 合成失败：{exc}", details={"provider": self.name}
            ) from exc

        if not audio_bytes:
            raise UpstreamError("Edge TTS 返回空音频", details={"provider": self.name})

        relative, url = self.storage.save_bytes(
            audio_bytes,
            f"edge_tts_{abs(hash(text[:24])) % 100000}.mp3",
            category="providers/audio",
        )
        duration_ms = _estimate_mp3_duration_ms(
            audio_bytes, int(self.extra.get("bitrate_kbps", 48))
        )

        return AudioResult(
            file_url=url,
            relative_path=relative,
            duration_ms=duration_ms,
            sample_rate=24000,
            voice=resolved_voice,
            model="edge-tts",
            raw={"provider": self.name, "emotion": emotion, "rate": rate_arg},
        )


def build_audio_provider(
    provider: str,
    *,
    api_key: str | None,
    base_url: str | None = None,
    model_name: str | None = None,
    extra: dict[str, Any] | None = None,
    storage: StorageService | None = None,
) -> AudioProvider:
    """按供应商标识构造音频 Provider。"""
    key = (provider or "").strip().lower()

    if key in {"edge-tts", "edge"}:
        return EdgeTTSAudioProvider(
            api_key=api_key,
            base_url=base_url,
            model_name=model_name,
            extra=extra,
            storage=storage,
        )
    if key in {"openai", "minimax", "openai-compatible"}:
        return OpenAIAudioProvider(
            api_key=api_key,
            base_url=base_url or DEFAULT_AUDIO_BASE,
            model_name=model_name,
            extra=extra,
            storage=storage,
        )

    raise ProviderUnavailableError(
        f"不支持的音频供应商：{provider}",
        details={"provider": provider, "supported": ["openai", "edge-tts", "minimax"]},
    )


__all__ = [
    "DEFAULT_AUDIO_BASE",
    "EDGE_VOICES",
    "EdgeTTSAudioProvider",
    "OPENAI_VOICES",
    "OpenAIAudioProvider",
    "build_audio_provider",
]
