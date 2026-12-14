"""VideoExecutor：视频节点执行器（首尾帧 / 图生视频）。"""

from __future__ import annotations

from typing import Any

from app.engine.executor import (
    CancelCheck,
    NodeExecutor,
    ProgressReport,
    _never_cancelled,
    _noop_report,
)
from app.models import CanvasNode
from app.providers.base import VideoResult
from app.providers.video import ASPECT_SIZES, DEFAULT_CAMERA
from app.services.exceptions import ValidationError


class VideoExecutor(NodeExecutor):
    """视频节点：收集 first_frame / last_frame / ref_images / prompt_in 生成视频。"""

    node_type = "video"
    media_type = "video"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}

        report(10, "收集分镜参数")
        aspect = str(config.get("aspect_ratio") or "9:16")
        width, height = ASPECT_SIZES.get(aspect, ASPECT_SIZES["9:16"])

        duration_sec = float(config.get("duration") or 5)
        duration_ms = max(1000, int(duration_sec * 1000))
        camera = str(config.get("camera") or DEFAULT_CAMERA)

        # 提示词：上游文本 + 自身 prompt
        own_prompt = str(config.get("prompt") or "").strip()
        upstream = self.upstream_text(node).strip()
        prompt = "\n".join(part for part in (upstream, own_prompt) if part).strip()

        # v1.1：注入上游资产的视觉锚点，保证跨镜头角色一致性
        prompt = self.apply_visual_anchors(prompt, self.upstream_visual_anchors(node))

        # 图像输入：首帧 / 尾帧 / 参考图
        first_frames = self.upstream_media_urls(node, "image")
        first_frame_url = self._handle_specific_url(node, "first_frame") or (
            first_frames[0] if first_frames else None
        )
        last_frame_url = self._handle_specific_url(node, "last_frame")
        reference_urls = self._handle_urls(node, "ref_images")

        if not prompt and not first_frame_url:
            raise ValidationError(
                "视频节点缺少输入：请提供提示词，或连接一张首帧图（first_frame）"
            )

        if is_cancelled():
            return {}

        report(35, "调用视频模型")
        provider = self.registry.video_provider()
        result: VideoResult = provider.generate_video(
            prompt or "静态画面运镜",
            first_frame_url=first_frame_url,
            last_frame_url=last_frame_url,
            reference_urls=reference_urls,
            duration_ms=duration_ms,
            width=width,
            height=height,
            camera=camera,
        )

        if is_cancelled():
            return {}

        report(88, "写入视频产物")
        take = self.add_take(
            node,
            media_type="video",
            file_url=result.file_url,
            duration_ms=result.duration_ms,
            meta={
                "prompt": prompt,
                "model": result.model,
                "width": result.width,
                "height": result.height,
                "aspect_ratio": aspect,
                "camera": camera,
                "first_frame_url": first_frame_url,
                "last_frame_url": last_frame_url,
                "reference_count": len(reference_urls),
                "provider_meta": result.raw,
            },
        )
        output = {
            "video_url": result.file_url,
            "take_id": take.id,
            "duration_ms": result.duration_ms,
            "aspect_ratio": aspect,
            "camera": camera,
            "model": result.model,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output

    # ---------------------------------------------------------------- 端口收集

    def _handle_urls(self, node: CanvasNode, handle: str) -> list[str]:
        """收集指定输入端口上的全部上游媒体 URL。"""
        urls: list[str] = []
        for edge in self._incoming(node):
            if edge.target_handle != handle:
                continue
            source = self._node(edge.source_node_id)
            if source is None:
                continue
            url = self._selected_take_url(source)
            if url:
                urls.append(url)
        return urls

    def _handle_specific_url(self, node: CanvasNode, handle: str) -> str | None:
        urls = self._handle_urls(node, handle)
        return urls[0] if urls else None


__all__ = ["VideoExecutor"]
