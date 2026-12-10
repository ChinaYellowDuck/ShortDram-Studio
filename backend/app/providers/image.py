"""图片供应商适配器：OpenAI Images 兼容协议 + 火山引擎即梦（Ark）兼容协议。

- OpenAI Images：`POST {base}/images/generations`，支持 b64_json 与 url 两种返回；
- 火山即梦 Ark：`POST {base}/images/generations`（同为 OpenAI 兼容形态，
  但模型名形如 `doubao-seedream-3-0-t2i-...`），此处按同一协议适配并允许
  `extra["response_format"]` 覆盖。

跨域下载的远程图片会被拉回本地 StorageService，保证产物 URL 统一为 `/media/...`
（避免前端遇到防盗链或过期链接）。
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Sequence
from typing import Any

import httpx
from app.providers.base import (
    ImageProvider,
    ImageResult,
    ProviderUnavailableError,
)
from app.providers.media import png_size
from app.services.exceptions import UpstreamError
from app.services.storage_service import StorageService, get_storage_service
from app.utils.logger import logger

DEFAULT_IMAGE_BASE = "https://api.openai.com/v1"
DEFAULT_ARK_BASE = "https://ark.cn-beijing.volces.com/api/v3"


def _guess_size(width: int, height: int) -> str:
    """把宽高映射到 OpenAI Images 支持的 size 档位。"""
    if width == height:
        return "1024x1024"
    if width > height:
        return "1792x1024"
    return "1024x1792"


class OpenAIImageProvider(ImageProvider):
    """OpenAI Images / 火山即梦兼容协议。"""

    name = "openai"

    def __init__(
        self,
        *args,
        storage: StorageService | None = None,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.storage = storage or get_storage_service()

    def _endpoint(self) -> str:
        base = self.base_url or DEFAULT_IMAGE_BASE
        return f"{base}/images/generations"

    def _build_payload(
        self,
        prompt: str,
        *,
        reference_urls: Sequence[str],
        width: int,
        height: int,
        negative_prompt: str | None,
        seed: int | None,
    ) -> dict[str, Any]:
        full_prompt = prompt
        if negative_prompt:
            full_prompt = f"{prompt}\n\n负面提示词：{negative_prompt}"

        payload: dict[str, Any] = {
            "model": self.model_name or "gpt-image-1",
            "prompt": full_prompt,
            "n": 1,
            "size": self.extra.get("size") or _guess_size(width, height),
            "response_format": self.extra.get("response_format", "b64_json"),
        }
        if seed is not None:
            payload["seed"] = seed
        # 图生图：把参考图 URL 透传给兼容端点（火山即梦使用 image 字段）
        if reference_urls:
            payload["image"] = list(reference_urls)[:4]
        return payload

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
        api_key = self._require_key()
        payload = self._build_payload(
            prompt,
            reference_urls=reference_urls,
            width=width,
            height=height,
            negative_prompt=negative_prompt,
            seed=seed,
        )
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

        try:
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                response = client.post(self._endpoint(), headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise UpstreamError(
                f"{self.name} 图片接口网络失败：{exc}", details={"provider": self.name}
            ) from exc

        if response.status_code >= 400:
            raise UpstreamError(
                f"{self.name} 图片接口失败（HTTP {response.status_code}）",
                details={
                    "provider": self.name,
                    "status": response.status_code,
                    "body": response.text[:400],
                },
            )

        data = response.json()
        items = data.get("data") or []
        if not items:
            raise UpstreamError(
                f"{self.name} 返回结构异常：缺少 data",
                details={"provider": self.name},
            )

        first = items[0]
        image_bytes = self._resolve_bytes(first)

        fmt = self.extra.get("suffix", "png")
        relative, url = self.storage.save_bytes(
            image_bytes,
            f"{self.name}_{abs(hash(prompt)) % 100000}.{fmt}",
            category="providers/images",
        )
        actual = png_size(image_bytes)
        out_w, out_h = actual if actual else (width, height)
        logger.info("{} 生成图片 {} ({} bytes)", self.name, relative, len(image_bytes))

        return ImageResult(
            file_url=url,
            relative_path=relative,
            width=out_w,
            height=out_h,
            model=self.model_name or "gpt-image-1",
            raw={"provider": self.name, "reference_count": len(reference_urls)},
        )

    def _resolve_bytes(self, item: dict[str, Any]) -> bytes:
        """从 b64_json 或 url 两种返回形态中拿到图片字节。"""
        b64 = item.get("b64_json")
        if b64:
            try:
                return base64.b64decode(b64)
            except (binascii.Error, ValueError) as exc:
                raise UpstreamError(
                    f"{self.name} 返回的 b64_json 无法解码", details={"provider": self.name}
                ) from exc

        remote_url = item.get("url")
        if not remote_url:
            raise UpstreamError(
                f"{self.name} 返回既无 b64_json 也无 url", details={"provider": self.name}
            )

        try:
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                remote = client.get(str(remote_url))
        except httpx.HTTPError as exc:
            raise UpstreamError(
                f"{self.name} 结果图片下载失败：{exc}", details={"provider": self.name}
            ) from exc

        if remote.status_code >= 400:
            raise UpstreamError(
                f"{self.name} 结果图片下载失败（HTTP {remote.status_code}）",
                details={"provider": self.name},
            )
        return remote.content


class VolcengineImageProvider(OpenAIImageProvider):
    """火山引擎即梦（Ark）—— OpenAI 兼容协议，仅默认端点不同。"""

    name = "volcengine"

    def _endpoint(self) -> str:
        base = self.base_url or DEFAULT_ARK_BASE
        return f"{base}/images/generations"


def build_image_provider(
    provider: str,
    *,
    api_key: str | None,
    base_url: str | None = None,
    model_name: str | None = None,
    extra: dict[str, Any] | None = None,
    storage: StorageService | None = None,
) -> ImageProvider:
    """按供应商标识构造图片 Provider。"""
    key = (provider or "").strip().lower()

    if key == "volcengine":
        return VolcengineImageProvider(
            api_key=api_key,
            base_url=base_url or DEFAULT_ARK_BASE,
            model_name=model_name,
            extra=extra,
            storage=storage,
        )
    if key in {"openai", "flux", "openai-compatible"}:
        return OpenAIImageProvider(
            api_key=api_key,
            base_url=base_url or DEFAULT_IMAGE_BASE,
            model_name=model_name,
            extra=extra,
            storage=storage,
        )

    raise ProviderUnavailableError(
        f"不支持的图片供应商：{provider}",
        details={"provider": provider, "supported": ["openai", "volcengine"]},
    )


__all__ = [
    "DEFAULT_ARK_BASE",
    "DEFAULT_IMAGE_BASE",
    "OpenAIImageProvider",
    "VolcengineImageProvider",
    "build_image_provider",
]
