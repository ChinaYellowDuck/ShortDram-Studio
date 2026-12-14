"""ImageExecutor：图片节点执行器（聚合 prompt 与多张参考图）。"""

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
from app.providers.base import ImageResult
from app.services.exceptions import ValidationError


class ImageExecutor(NodeExecutor):
    """图片节点：聚合 prompt + 多张参考图后文生图/图生图。"""

    node_type = "image"
    media_type = "image"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}
        own_prompt = str(config.get("prompt") or "").strip()
        upstream = self.upstream_text(node).strip()

        report(15, "聚合提示词与参考图")
        prompt = "\n".join(part for part in (upstream, own_prompt) if part)

        # v1.1：上游引用了带视觉锚点的资产时，把锚点作为「角色/场景设定」注入，
        # 保证同一角色的不同镜头出图一致（去重后追加，不覆盖原提示词）。
        prompt = self.apply_visual_anchors(prompt, self.upstream_visual_anchors(node))

        if not prompt:
            raise ValidationError("图片节点缺少提示词：请填写 prompt 或连接上游文本节点")

        reference_urls = self.upstream_media_urls(node, "image")
        width = int(config.get("width") or 1024)
        height = int(config.get("height") or 1024)
        negative = config.get("negative_prompt")
        seed = config.get("seed")

        if is_cancelled():
            return {}

        report(40, "调用图片模型")
        provider = self.registry.image_provider()
        result: ImageResult = provider.generate_image(
            prompt,
            reference_urls=reference_urls,
            width=width,
            height=height,
            negative_prompt=str(negative) if negative else None,
            seed=int(seed) if seed is not None else None,
        )

        if is_cancelled():
            return {}

        report(85, "保存生成结果")
        take = self.add_take(
            node,
            media_type="image",
            file_url=result.file_url,
            thumbnail_url=result.thumbnail_url,
            meta={
                "prompt": prompt,
                "model": result.model,
                "width": result.width,
                "height": result.height,
                "reference_count": len(reference_urls),
                "reference_urls": reference_urls,
            },
        )
        output = {
            "image_url": result.file_url,
            "take_id": take.id,
            "width": result.width,
            "height": result.height,
            "model": result.model,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


__all__ = ["ImageExecutor"]
