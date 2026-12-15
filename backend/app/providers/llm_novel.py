"""LLM 的小说改编与提示词提炼能力（v1.1-2）。

从 `llm.py` 抽出以控制单文件 ≤400 行：
- 短剧编剧 System Prompt 与用户提示词拼装；
- 人物 / 资产提示词 JSON 抽取与解析；
- 复用 `llm._extract_json_array` 的容错抽取能力。
"""

from __future__ import annotations

import json
from typing import Any, Literal

from app.providers.base import PromptAssetSpec, PromptExtractionResult

#: 小说 → 短剧剧本的系统提示词
NOVEL_TO_SCRIPT_SYSTEM_PROMPT = (
    "你是一名资深短剧编剧，擅长把小说原文改编为节奏紧凑、反转有力的竖屏短剧剧本。"
    "严格按以下格式输出：\n"
    "1. 开头用一行【剧名】标明剧名；\n"
    "2. 每场以「第N场 | 场景：xxx | 时间：日/夜 | 人物：A、B」作为场次头；\n"
    "3. 场内用「△」描写画面动作，用「角色名：台词」写对白；\n"
    "4. 在关键转折处标注「【反转】」或「【卡点】」，并给出情绪说明；\n"
    "5. 控制节奏：每 15~20 秒一个小高潮，结尾留钩子。\n"
    "只输出剧本正文，不要解释。"
)

#: 人物提示词提炼 System Prompt
CHARACTER_PROMPT_SYSTEM = (
    "你是一名角色概念设计师。请从给定的剧本/小说中提炼全部主要人物，"
    "为每个人物生成定妆照提示词。严格只输出 JSON 数组，不要任何解释或代码块。"
    "每个元素字段："
    '{"name": "人物名", "asset_type": "character", '
    '"description": "身份与性格一句话", "visual_anchor": "跨镜头一致的外观锚点：'
    '年龄/发型/服装/配色/气质", "prompt": "三视图定妆照完整提示词", '
    '"tags": ["标签1", "标签2"]}'
)

#: 场景 / 道具提示词提炼 System Prompt
ASSET_PROMPT_SYSTEM = (
    "你是一名场景与美术概念设计师。请从给定的剧本/小说中提炼全部关键场景与道具，"
    "为它们生成概念图提示词。严格只输出 JSON 数组，不要任何解释或代码块。"
    "每个元素字段："
    '{"name": "场景或道具名", "asset_type": "scene 或 prop", '
    '"description": "用途与剧情作用", "visual_anchor": "跨镜头一致的外观锚点", '
    '"prompt": "概念图完整提示词", "tags": ["标签"]}'
)


def build_novel_prompt(
    novel: str,
    *,
    style: str,
    episode_count: int,
    target_duration_sec: int,
) -> str:
    """拼装小说改编的用户提示词。"""
    return (
        f"题材风格：{style}\n"
        f"集数：{episode_count} 集（每集约 {target_duration_sec} 秒）\n"
        f"请把以下小说原文改编为短剧剧本：\n\n{novel}"
    )


def build_extract_prompt(script: str, *, kind: Literal["character", "asset"], style: str) -> str:
    """拼装提示词提炼的用户提示词。"""
    target = "人物（character）" if kind == "character" else "场景与道具（scene / prop）"
    style_line = f"整体题材风格：{style}\n" if style else ""
    return (
        f"{style_line}请从以下剧本/小说中提炼全部 {target}，并输出 JSON 数组。\n\n{script}"
    )


def parse_prompt_items(
    text: str,
    *,
    kind: Literal["character", "asset"],
    extract_json_array: Any,
) -> list[PromptAssetSpec]:
    """把模型输出解析为 `PromptAssetSpec` 列表（容错：字段缺省与类型兜底）。"""
    payloads = extract_json_array(text)
    items: list[PromptAssetSpec] = []
    for index, item in enumerate(payloads):
        if not isinstance(item, dict):
            continue
        fallback = "角色" if kind == "character" else "资产"
        name = str(item.get("name") or "").strip() or f"未命名{fallback}{index + 1}"
        raw_type = str(item.get("asset_type") or "").strip().lower()
        if kind == "character":
            asset_type = "character"
        else:
            # 资产提炼只允许 scene / prop；模型给出其它值则按 scene 兜底
            asset_type = raw_type if raw_type in {"scene", "prop"} else "scene"
        tags_raw = item.get("tags")
        tags: list[str] = []
        if isinstance(tags_raw, list):
            tags = [str(t) for t in tags_raw if isinstance(t, (str, int))]
        items.append(
            PromptAssetSpec(
                name=name,
                asset_type=asset_type,
                description=str(item.get("description") or "").strip(),
                visual_anchor=str(item.get("visual_anchor") or "").strip(),
                prompt=str(item.get("prompt") or "").strip(),
                tags=tags,
            )
        )
    return items


def build_extraction_result(
    items: list[PromptAssetSpec],
    *,
    kind: Literal["character", "asset"],
    model: str,
    raw_text: str,
) -> PromptExtractionResult:
    """组装 `PromptExtractionResult` 与可读摘要。"""
    label = "人物" if kind == "character" else "场景/道具"
    lines = [f"共提炼 {len(items)} 个{label}："]
    for index, item in enumerate(items, start=1):
        anchor = f"（锚点：{item.visual_anchor}）" if item.visual_anchor else ""
        lines.append(f"{index}. {item.name}{anchor}")
    return PromptExtractionResult(
        items=items,
        summary="\n".join(lines) if items else f"未提炼到任何{label}",
        model=model,
        raw={"kind": kind, "raw_text": raw_text[:1000]},
    )


def dumps_items(items: list[PromptAssetSpec]) -> str:
    """调试辅助：把条目序列化为 JSON 字符串。"""
    return json.dumps([item.to_dict() for item in items], ensure_ascii=False)


class NovelCapabilityMixin:
    """给 LLM Provider 注入小说改编与提示词提炼能力。

    子类需实现 `_ask(system, user) -> str`（同步返回模型文本），
    从而让 OpenAI 兼容与 Anthropic 两种协议共享同一套提示词与解析逻辑。
    """

    name: str = "llm"
    model_name: str | None = None

    def _ask(self, system: str, user: str) -> str:  # pragma: no cover - 由子类实现
        raise NotImplementedError

    def _model(self) -> str:
        return self.model_name or "unknown"

    def novel_to_script(
        self,
        novel: str,
        *,
        style: str = "悬疑反转短剧",
        episode_count: int = 1,
        target_duration_sec: int = 90,
    ) -> Any:
        from app.providers.base import TextResult  # noqa: PLC0415

        user = build_novel_prompt(
            novel,
            style=style,
            episode_count=max(1, int(episode_count)),
            target_duration_sec=max(15, int(target_duration_sec)),
        )
        text = self._ask(NOVEL_TO_SCRIPT_SYSTEM_PROMPT, user)
        return TextResult(
            text=text,
            model=self._model(),
            usage={"provider": self.name},
            raw={"provider": self.name, "style": style, "episode_count": episode_count},
        )

    def extract_prompts(
        self,
        script: str,
        *,
        kind: Literal["character", "asset"] = "character",
        style: str = "",
    ) -> PromptExtractionResult:
        from app.providers.llm import _extract_json_array  # noqa: PLC0415  —— 复用容错抽取

        system = CHARACTER_PROMPT_SYSTEM if kind == "character" else ASSET_PROMPT_SYSTEM
        user = build_extract_prompt(script, kind=kind, style=style)
        raw_text = self._ask(system, user)
        items = parse_prompt_items(raw_text, kind=kind, extract_json_array=_extract_json_array)
        if not items:
            # 模型没按 JSON 输出时不抛错，转成可读降级摘要，避免整条链路失败
            return PromptExtractionResult(
                items=[],
                summary=f"未能从模型输出中解析{('人物' if kind == 'character' else '资产')}条目",
                model=self._model(),
                raw={"kind": kind, "raw_text": raw_text[:1000]},
            )
        return build_extraction_result(items, kind=kind, model=self._model(), raw_text=raw_text)


__all__ = [
    "ASSET_PROMPT_SYSTEM",
    "CHARACTER_PROMPT_SYSTEM",
    "NOVEL_TO_SCRIPT_SYSTEM_PROMPT",
    "NovelCapabilityMixin",
    "build_extract_prompt",
    "build_extraction_result",
    "build_novel_prompt",
    "dumps_items",
    "parse_prompt_items",
]
