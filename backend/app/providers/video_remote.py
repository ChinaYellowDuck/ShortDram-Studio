"""远端视频供应商适配器：Seedance / Kling / MiniMax 兼容协议。

通用范式：「提交任务 → 轮询状态 → 下载结果 → 落盘 StorageService」。
从 `providers/video.py` 抽出以控制单文件行数。
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import httpx
from app.providers.base import VideoProvider, VideoResult
from app.services.exceptions import UpstreamError
from app.services.storage_service import StorageService, get_storage_service

#: 各厂商默认 API 端点
DEFAULT_ARK_BASE = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_KLING_BASE = "https://api.klingai.com"
DEFAULT_MINIMAX_BASE = "https://api.minimax.chat"

#: 视为「已完成」的状态词
DONE_STATES = frozenset({"succeeded", "success", "completed", "done"})
#: 视为「已失败」的状态词
FAILED_STATES = frozenset({"failed", "error", "cancelled", "canceled"})


class RemoteVideoProvider(VideoProvider):
    """远端视频供应商基类：提交 + 轮询 + 下载。"""

    name = "remote"
    poll_interval = 2.0
    poll_timeout = 300.0

    # ---- 子类实现 ----
    def _submit(self, client: httpx.Client, payload: dict[str, Any]) -> str:
        raise NotImplementedError

    def _query(self, client: httpx.Client, task_id: str) -> tuple[str, str | None]:
        """返回 (状态, 结果视频 URL)。"""
        raise NotImplementedError

    def _build_payload(self, **kwargs: Any) -> dict[str, Any]:
        raise NotImplementedError

    # ---- 公共 ----
    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._require_key()}",
            "Content-Type": "application/json",
        }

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
        storage: StorageService | None = None,
    ) -> VideoResult:
        self._require_key()
        payload = self._build_payload(
            prompt=prompt,
            first_frame_url=first_frame_url,
            last_frame_url=last_frame_url,
            reference_urls=reference_urls,
            duration_ms=duration_ms,
            width=width,
            height=height,
        )

        try:
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                task_id = self._submit(client, payload)
                video_url = self._poll(client, task_id)
                remote = client.get(video_url)
        except httpx.HTTPError as exc:
            raise UpstreamError(
                f"{self.name} 视频接口网络失败：{exc}", details={"provider": self.name}
            ) from exc

        if remote.status_code >= 400:
            raise UpstreamError(
                f"{self.name} 结果视频下载失败（HTTP {remote.status_code}）",
                details={"provider": self.name},
            )

        target = storage or get_storage_service()
        relative, url = target.save_bytes(
            remote.content,
            f"{self.name}_{abs(hash(prompt)) % 100000}.mp4",
            category="providers/videos",
        )
        return VideoResult(
            file_url=url,
            relative_path=relative,
            duration_ms=duration_ms,
            width=width,
            height=height,
            model=self.model_name or self.name,
            raw={"provider": self.name, "task_id": task_id},
        )

    def _poll(self, client: httpx.Client, task_id: str) -> str:
        deadline = time.time() + self.poll_timeout
        while time.time() < deadline:
            status, url = self._query(client, task_id)
            if status in DONE_STATES and url:
                return url
            if status in FAILED_STATES:
                raise UpstreamError(
                    f"{self.name} 视频生成失败（状态 {status}）",
                    details={"provider": self.name, "task_id": task_id},
                )
            time.sleep(self.poll_interval)
        raise UpstreamError(
            f"{self.name} 视频生成超时", details={"provider": self.name, "task_id": task_id}
        )


class SeedanceVideoProvider(RemoteVideoProvider):
    """火山引擎 Seedance（Ark）图生视频协议。"""

    name = "seedance"

    def _endpoint(self) -> str:
        return f"{self.base_url or DEFAULT_ARK_BASE}/contents/generations/tasks"

    def _build_payload(self, **kwargs: Any) -> dict[str, Any]:
        prompt = kwargs["prompt"]
        first_frame_url = kwargs.get("first_frame_url")
        last_frame_url = kwargs.get("last_frame_url")
        reference_urls = kwargs.get("reference_urls") or ()
        duration_ms = int(kwargs.get("duration_ms") or 5000)
        width = int(kwargs.get("width") or 720)
        height = int(kwargs.get("height") or 1280)

        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        if first_frame_url:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": first_frame_url},
                    "role": "first_frame",
                }
            )
        if last_frame_url:
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": last_frame_url},
                    "role": "last_frame",
                }
            )
        for ref in list(reference_urls)[:4]:
            content.append({"type": "image_url", "image_url": {"url": ref}})

        return {
            "model": self.model_name or "seedance-1-0-lite-i2v",
            "content": content,
            "duration": max(1, round(duration_ms / 1000)),
            "ratio": f"{width}:{height}",
        }

    def _submit(self, client: httpx.Client, payload: dict[str, Any]) -> str:
        response = client.post(self._endpoint(), headers=self._headers(), json=payload)
        if response.status_code >= 400:
            raise UpstreamError(
                f"{self.name} 提交失败（HTTP {response.status_code}）",
                details={"provider": self.name, "body": response.text[:400]},
            )
        data = response.json()
        task_id = data.get("id") or data.get("task_id")
        if not task_id:
            raise UpstreamError(f"{self.name} 返回缺少任务 ID", details={"provider": self.name})
        return str(task_id)

    def _query(self, client: httpx.Client, task_id: str) -> tuple[str, str | None]:
        response = client.get(f"{self._endpoint()}/{task_id}", headers=self._headers())
        if response.status_code >= 400:
            return "failed", None
        data = response.json()
        status = str(data.get("status") or "").lower()
        content = data.get("content") or {}
        url = content.get("video_url") if isinstance(content, dict) else None
        return status, str(url) if url else None


class KlingVideoProvider(RemoteVideoProvider):
    """快手可灵（Kling）图生视频协议。"""

    name = "kling"

    def _endpoint(self) -> str:
        return f"{self.base_url or DEFAULT_KLING_BASE}/v1/videos/image2video"

    def _build_payload(self, **kwargs: Any) -> dict[str, Any]:
        duration_ms = int(kwargs.get("duration_ms") or 5000)
        width = int(kwargs.get("width") or 720)
        height = int(kwargs.get("height") or 1280)
        payload: dict[str, Any] = {
            "model_name": self.model_name or "kling-v1",
            "prompt": kwargs["prompt"],
            "duration": str(max(1, round(duration_ms / 1000))),
            "aspect_ratio": f"{width}:{height}",
        }
        if kwargs.get("first_frame_url"):
            payload["image"] = kwargs["first_frame_url"]
        if kwargs.get("last_frame_url"):
            payload["image_tail"] = kwargs["last_frame_url"]
        return payload

    def _submit(self, client: httpx.Client, payload: dict[str, Any]) -> str:
        response = client.post(self._endpoint(), headers=self._headers(), json=payload)
        if response.status_code >= 400:
            raise UpstreamError(
                f"{self.name} 提交失败（HTTP {response.status_code}）",
                details={"provider": self.name, "body": response.text[:400]},
            )
        data = response.json().get("data") or {}
        task_id = data.get("task_id")
        if not task_id:
            raise UpstreamError(f"{self.name} 返回缺少 task_id", details={"provider": self.name})
        return str(task_id)

    def _query(self, client: httpx.Client, task_id: str) -> tuple[str, str | None]:
        response = client.get(f"{self._endpoint()}/{task_id}", headers=self._headers())
        if response.status_code >= 400:
            return "failed", None
        data = response.json().get("data") or {}
        status = str(data.get("task_status") or "").lower()
        videos = (data.get("task_result") or {}).get("videos") or []
        url = videos[0].get("url") if videos else None
        mapped = {"succeed": "succeeded", "failed": "failed", "processing": "running"}.get(
            status, status
        )
        return mapped, str(url) if url else None


class MiniMaxVideoProvider(RemoteVideoProvider):
    """MiniMax 视频生成协议。"""

    name = "minimax"

    def _endpoint(self) -> str:
        return f"{self.base_url or DEFAULT_MINIMAX_BASE}/v1/video_generation"

    def _build_payload(self, **kwargs: Any) -> dict[str, Any]:
        duration_ms = int(kwargs.get("duration_ms") or 5000)
        payload: dict[str, Any] = {
            "model": self.model_name or "video-01",
            "prompt": kwargs["prompt"],
            # MiniMax 最短 6 秒
            "duration": max(6, round(duration_ms / 1000)),
        }
        if kwargs.get("first_frame_url"):
            payload["first_frame_image"] = kwargs["first_frame_url"]
        if kwargs.get("last_frame_url"):
            payload["last_frame_image"] = kwargs["last_frame_url"]
        return payload

    def _submit(self, client: httpx.Client, payload: dict[str, Any]) -> str:
        response = client.post(self._endpoint(), headers=self._headers(), json=payload)
        if response.status_code >= 400:
            raise UpstreamError(
                f"{self.name} 提交失败（HTTP {response.status_code}）",
                details={"provider": self.name, "body": response.text[:400]},
            )
        task_id = response.json().get("task_id")
        if not task_id:
            raise UpstreamError(f"{self.name} 返回缺少 task_id", details={"provider": self.name})
        return str(task_id)

    def _query(self, client: httpx.Client, task_id: str) -> tuple[str, str | None]:
        response = client.get(
            f"{self._endpoint()}/query", headers=self._headers(), params={"task_id": task_id}
        )
        if response.status_code >= 400:
            return "failed", None
        data = response.json()
        status = str(data.get("status") or "").lower()
        mapped = {"success": "succeeded", "processing": "running", "fail": "failed"}.get(
            status, status
        )
        file_id = data.get("file_id")
        if not file_id:
            return mapped, None
        # 必须拼绝对 URL：base_url 为空时直接拼接会得到相对路径，
        # httpx 下载会报 "unknown url type"
        base = (self.base_url or DEFAULT_MINIMAX_BASE).rstrip("/")
        return mapped, f"{base}/v1/files/retrieve?file_id={file_id}"


__all__ = [
    "DEFAULT_ARK_BASE",
    "DEFAULT_KLING_BASE",
    "DEFAULT_MINIMAX_BASE",
    "DONE_STATES",
    "FAILED_STATES",
    "KlingVideoProvider",
    "MiniMaxVideoProvider",
    "RemoteVideoProvider",
    "SeedanceVideoProvider",
]
