"""TextExecutor：文本节点执行器。"""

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
from app.providers.base import TextResult
from app.services.exceptions import ValidationError


class TextExecutor(NodeExecutor):
    """文本节点：调用 LLM 扩写/改写，或直出自身文本。"""

    node_type = "text"
    media_type = "text"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}
        own_text = str(config.get("text") or config.get("prompt") or "").strip()
        upstream = self.upstream_text(node).strip()
        action = str(config.get("action") or "expand")
        max_tokens = int(config.get("max_tokens") or 1024)

        report(15, "收集上游文本")
        base_prompt = "\n".join(part for part in (upstream, own_text) if part)

        if not base_prompt:
            raise ValidationError("文本节点为空：请填写文本内容或连接上游文本节点")

        if is_cancelled():
            return {}

        report(35, "调用文本模型")
        provider = self.registry.text_provider()

        system_prompt = None
        if action == "expand":
            system_prompt = "你是专业的短剧编剧，请扩写并润色以下内容，保持画面感与节奏。"
        elif action == "rewrite":
            system_prompt = "请在不改变含义的前提下改写以下文本，使其更精炼有力。"
        elif action == "translate":
            system_prompt = "请把以下文本翻译为英文，保留影视台词的语感。"

        result: TextResult = provider.complete(
            base_prompt, system=system_prompt, max_tokens=max_tokens
        )

        if is_cancelled():
            return {}

        report(80, "写入生成结果")
        take = self.add_take(
            node,
            media_type="text",
            content_text=result.text,
            meta={
                "action": action,
                "model": result.model,
                "usage": result.usage,
                "upstream_used": bool(upstream),
            },
        )
        output = {
            "text": result.text,
            "take_id": take.id,
            "model": result.model,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


__all__ = ["TextExecutor"]
