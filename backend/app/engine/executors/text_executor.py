"""TextExecutor：文本节点执行器。

支持 action 模式（v1.1-2 扩展）：
- `passthrough`：不调 LLM，原文直出（小说原文入口）；
- `novel_to_script`：小说 → 短剧剧本（调用 provider.novel_to_script）；
- `extract_characters`：提炼人物提示词（结构化写入 config.extracted_items）；
- `extract_assets`：提炼场景/道具提示词；
- `expand` / `rewrite` / `translate`：原有 LLM 文本处理。

`extract_*` 的产物写入 `node.config["extracted_items"]` 与 `output["items"]`，
供 `expand-prompts` 一键铺成 ImageNode（与可选的资产库草稿）。
"""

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
from app.providers.base import PromptExtractionResult, TextResult
from app.services.exceptions import ValidationError

#: 文本节点的全部 action 取值
TEXT_ACTIONS: tuple[str, ...] = (
    "passthrough",
    "novel_to_script",
    "extract_characters",
    "extract_assets",
    "expand",
    "rewrite",
    "translate",
)

#: 会产出结构化条目（extracted_items）的 action
EXTRACTION_ACTIONS: dict[str, str] = {
    "extract_characters": "character",
    "extract_assets": "asset",
}

_SYSTEM_PROMPTS: dict[str, str] = {
    "expand": "你是专业的短剧编剧，请扩写并润色以下内容，保持画面感与节奏。",
    "rewrite": "请在不改变含义的前提下改写以下文本，使其更精炼有力。",
    "translate": "请把以下文本翻译为英文，保留影视台词的语感。",
}


class TextExecutor(NodeExecutor):
    """文本节点：LLM 扩写/改写，小说转剧本，人物/资产提示词提炼。"""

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
        style = str(config.get("style") or "悬疑反转短剧")

        report(15, "收集上游文本")
        base_prompt = "\n".join(part for part in (upstream, own_text) if part)

        if not base_prompt:
            raise ValidationError("文本节点为空：请填写文本内容或连接上游文本节点")

        if is_cancelled():
            return {}

        # ------------------------------ 结构化提炼（人物 / 资产提示词）
        if action in EXTRACTION_ACTIONS:
            return self._run_extract(
                node,
                base_prompt,
                kind=EXTRACTION_ACTIONS[action],
                style=style,
                report=report,
                is_cancelled=is_cancelled,
            )

        # ------------------------------ 小说 → 短剧剧本
        if action == "novel_to_script":
            return self._run_novel_to_script(
                node,
                base_prompt,
                style=style,
                episode_count=int(config.get("episode_count") or 1),
                target_duration_sec=int(config.get("target_duration_sec") or 90),
                report=report,
                is_cancelled=is_cancelled,
            )

        # ------------------------------ 原文直出（不调 LLM）
        if action == "passthrough":
            return self._run_passthrough(node, base_prompt, report=report)

        # ------------------------------ 原有 LLM 处理
        report(35, "调用文本模型")
        provider = self.registry.text_provider()
        result: TextResult = provider.complete(
            base_prompt,
            system=_SYSTEM_PROMPTS.get(action),
            max_tokens=max_tokens,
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
            "action": action,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output

    # ---------------------------------------------------------------- 分支

    def _run_passthrough(
        self,
        node: CanvasNode,
        text: str,
        *,
        report: ProgressReport,
    ) -> dict[str, Any]:
        """原文直出：不调 LLM，直接写入 Take 与 output.text。"""
        report(60, "写入原文")
        take = self.add_take(
            node,
            media_type="text",
            content_text=text,
            meta={"action": "passthrough", "model": "passthrough", "upstream_used": True},
        )
        output = {
            "text": text,
            "take_id": take.id,
            "model": "passthrough",
            "action": "passthrough",
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output

    def _run_novel_to_script(
        self,
        node: CanvasNode,
        novel: str,
        *,
        style: str,
        episode_count: int,
        target_duration_sec: int,
        report: ProgressReport,
        is_cancelled: CancelCheck,
    ) -> dict[str, Any]:
        """小说 → 短剧剧本。"""
        report(35, "改编短剧剧本")
        provider = self.registry.text_provider()
        result = provider.novel_to_script(
            novel,
            style=style,
            episode_count=episode_count,
            target_duration_sec=target_duration_sec,
        )
        if is_cancelled():
            return {}

        report(80, "写入剧本结果")
        take = self.add_take(
            node,
            media_type="text",
            content_text=result.text,
            meta={
                "action": "novel_to_script",
                "model": result.model,
                "style": style,
                "episode_count": episode_count,
                "target_duration_sec": target_duration_sec,
            },
        )
        output = {
            "text": result.text,
            "take_id": take.id,
            "model": result.model,
            "action": "novel_to_script",
            "style": style,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output

    def _run_extract(
        self,
        node: CanvasNode,
        script: str,
        *,
        kind: str,
        style: str,
        report: ProgressReport,
        is_cancelled: CancelCheck,
    ) -> dict[str, Any]:
        """提炼人物 / 资产提示词：结构化条目写入 config 与 output。"""
        report(35, "提炼提示词")
        provider = self.registry.text_provider()
        result: PromptExtractionResult = provider.extract_prompts(
            script,
            kind="character" if kind == "character" else "asset",
            style=style,
        )
        if is_cancelled():
            return {}

        items_payload = [item.to_dict() for item in result.items]

        # 写回 config.extracted_items（须先 flush 后再改 config 并 flush）
        config = dict(node.config or {})
        config["extracted_items"] = items_payload
        config["extracted_kind"] = kind
        node.config = config

        action = "extract_characters" if kind == "character" else "extract_assets"
        report(80, "写入提炼结果")
        take = self.add_take(
            node,
            media_type="text",
            content_text=result.summary or f"共提炼 {len(items_payload)} 个条目",
            meta={
                "action": action,
                "model": result.model,
                "item_count": len(items_payload),
                "kind": kind,
            },
        )
        output = {
            "items": items_payload,
            "item_count": len(items_payload),
            "summary": result.summary,
            "take_id": take.id,
            "model": result.model,
            "action": action,
            "kind": kind,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


__all__ = ["EXTRACTION_ACTIONS", "TEXT_ACTIONS", "TextExecutor"]
