"""ScriptExecutor：脚本节点执行器（LLM 输出结构化分镜）。"""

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
from app.providers.base import ScriptResult
from app.services.exceptions import ValidationError


class ScriptExecutor(NodeExecutor):
    """脚本节点：LLM 输出结构化分镜列表。"""

    node_type = "script"
    media_type = "script"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}
        own_story = str(config.get("story") or config.get("text") or "").strip()
        upstream = self.upstream_text(node).strip()

        report(15, "收集故事梗概")
        story = "\n".join(part for part in (upstream, own_story) if part).strip()
        if not story:
            raise ValidationError("脚本节点缺少故事梗概：请填写文本或连接上游文本节点")

        shot_count = int(config.get("shot_count") or 4)
        style = str(config.get("style") or "悬疑反转短剧")

        if is_cancelled():
            return {}

        report(40, "调用模型拆解分镜")
        provider = self.registry.text_provider()
        result: ScriptResult = provider.script(story, shot_count=shot_count, style=style)

        if is_cancelled():
            return {}

        report(85, "写入分镜数据")
        shots_payload = [shot.to_dict() for shot in result.shots]

        # 分镜同时写入 config（供 expand-script 与前端渲染）与 Take
        new_config = dict(config)
        new_config["shots"] = shots_payload
        new_config["synopsis"] = result.synopsis
        node.config = new_config

        take = self.add_take(
            node,
            media_type="script",
            content_text=result.synopsis,
            meta={
                "shots": shots_payload,
                "model": result.model,
                "shot_count": len(shots_payload),
                "style": style,
            },
        )
        output = {
            "shots": shots_payload,
            "synopsis": result.synopsis,
            "take_id": take.id,
            "shot_count": len(shots_payload),
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


__all__ = ["ScriptExecutor"]
