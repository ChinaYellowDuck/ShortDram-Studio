"""离线规则式规划器：无 LLM Key 时也能产出合法可用的画布计划。

从 `copilot_service.py` 抽出，保持单文件 ≤400 行规范。
"""

from __future__ import annotations

import re
from typing import Any

_CHINESE_NUMERALS = {
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
}

_STYLE_KEYWORDS = ("悬疑", "甜宠", "都市", "古装", "科幻", "恐怖", "喜剧")


def extract_shot_count(text: str, default: int = 4) -> int:
    """从指令里解析镜头数量（支持中文数字与「3 个镜头」「4 镜头」等写法）。"""
    # 数字与量词之间允许空格；量词可选（"4 镜头" / "4 个镜头" / "4 场" 均可）
    match = re.search(
        r"([0-9]+|[一二两三四五六七八])\s*(?:个|幕|场)?\s*(?:镜头|镜|场)",
        text or "",
    )
    if match:
        raw = match.group(1)
        value = int(raw) if raw.isdigit() else _CHINESE_NUMERALS.get(raw, default)
        return max(1, min(value, 12))

    # 兜底：任意 "N 个" 短语（如「做 3 个画面」）。排除「一个」这种泛指用法。
    fallback = re.search(r"([2-9]|[0-9]{2,}|[二两三四五六七八])\s*个", text or "")
    if fallback:
        raw = fallback.group(1)
        value = int(raw) if raw.isdigit() else _CHINESE_NUMERALS.get(raw, default)
        return max(1, min(value, 12))
    return default


def extract_style(text: str) -> str:
    """识别风格关键词。"""
    for keyword in _STYLE_KEYWORDS:
        if keyword in (text or ""):
            return f"{keyword}反转短剧"
    return "悬疑反转短剧"


class MockPlanner:
    """规则式规划器：产出「文本 → 角色图 → 脚本 → N 镜头视频（+ 配音）」计划。"""

    def plan(self, instruction: str, board: dict[str, Any] | None = None) -> dict[str, Any]:
        text = (instruction or "").strip()
        shot_count = extract_shot_count(text)
        style = extract_style(text)
        want_video = "视频" in text or "短剧" in text or "开场" in text
        want_audio = "配音" in text or "音频" in text or "旁白" in text

        asset_pool = (board or {}).get("assets") or []
        reusable_character = self._pick_character_asset(asset_pool, text)

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        skills: list[dict[str, Any]] = []

        # $N 占位符的全局索引：instantiate_asset 与 batch_create_nodes 共用一套。
        # `offset` = 由 instantiate_asset 预先创建的节点数，batch 内第 i 个节点
        # 的全局索引即为 i + offset。
        offset = 0
        character_index: int | None = None

        # 0) 若项目已有角色资产，优先复用（保证跨镜头一致性）
        if reusable_character:
            skills.append(
                {
                    "skill": "instantiate_asset",
                    "arguments": {
                        "asset_id": reusable_character["id"],
                        "position_x": 420,
                        "position_y": 0,
                        "title": reusable_character.get("name") or "角色参考图",
                    },
                }
            )
            character_index = 0
            offset = 1

        def global_index(local: int) -> int:
            return local + offset

        # 1) 故事文本
        nodes.append(
            {
                "node_type": "text",
                "title": "故事梗概",
                "position_x": 0,
                "position_y": 0,
                "config": {"text": text or "一个悬疑反转的短剧开场"},
            }
        )
        text_index = global_index(0)

        # 2) 角色参考图：有资产则复用，否则新建
        if character_index is None:
            nodes.append(
                {
                    "node_type": "image",
                    "title": "角色参考图",
                    "position_x": 420,
                    "position_y": 0,
                    "config": {
                        "prompt": f"{style} 主角定妆照，三视图参考",
                        "aspect_ratio": "9:16",
                    },
                }
            )
            character_index = global_index(1)
            edges.append(
                {
                    "source_node_id": f"${text_index}",
                    "source_handle": "text_out",
                    "target_node_id": f"${character_index}",
                    "target_handle": "prompt_in",
                }
            )

        # 3) 脚本分镜
        script_index = global_index(len(nodes))
        nodes.append(
            {
                "node_type": "script",
                "title": f"{shot_count} 镜头分镜",
                "position_x": 840,
                "position_y": 0,
                "config": {"shot_count": shot_count, "style": style},
            }
        )
        edges.append(
            {
                "source_node_id": f"${text_index}",
                "source_handle": "text_out",
                "target_node_id": f"${script_index}",
                "target_handle": "text_in",
            }
        )

        # 4) 每条镜头：视频（+ 可选配音）
        for index in range(shot_count):
            column_x = 1260
            row_y = index * 240
            video_index = global_index(len(nodes))
            nodes.append(
                {
                    "node_type": "video",
                    "title": f"镜头{index + 1}·视频",
                    "position_x": column_x,
                    "position_y": row_y,
                    "config": {
                        "prompt": f"镜头{index + 1}，{style}",
                        "aspect_ratio": "9:16",
                        "duration": 5,
                        "camera": "推镜",
                    },
                }
            )
            edges.append(
                {
                    "source_node_id": f"${script_index}",
                    "source_handle": "shots_out",
                    "target_node_id": f"${video_index}",
                    "target_handle": "prompt_in",
                }
            )
            edges.append(
                {
                    "source_node_id": f"${character_index}",
                    "source_handle": "image_out",
                    "target_node_id": f"${video_index}",
                    "target_handle": "first_frame",
                }
            )

            if want_audio:
                audio_index = global_index(len(nodes))
                nodes.append(
                    {
                        "node_type": "audio",
                        "title": f"镜头{index + 1}·配音",
                        "position_x": column_x,
                        "position_y": row_y + 380,
                        "config": {"text": f"镜头{index + 1} 的台词"},
                    }
                )
                edges.append(
                    {
                        "source_node_id": f"${script_index}",
                        "source_handle": "shots_out",
                        "target_node_id": f"${audio_index}",
                        "target_handle": "text_in",
                    }
                )

        skills.append({"skill": "batch_create_nodes", "arguments": {"nodes": nodes}})
        if edges:
            skills.append({"skill": "connect_nodes", "arguments": {"edges": edges}})
        if want_video:
            # 运行角色图与脚本节点，快速产出首轮可用素材
            skills.append(
                {
                    "skill": "run_nodes",
                    "arguments": {"node_ids": [f"${character_index}", f"${script_index}"]},
                }
            )

        reused_note = (
            f"（复用已有角色资产「{reusable_character.get('name')}」）"
            if reusable_character
            else ""
        )
        return {
            "summary": (
                f"已规划：故事文本 → 角色参考图 → {shot_count} 镜头分镜"
                f"{' → 视频' if want_video else ''}{' → 配音' if want_audio else ''}"
                f"{reused_note}"
            ),
            "skills": skills,
        }

        reused_note = (
            f"（复用已有角色资产「{reusable_character.get('name')}」）"
            if reusable_character
            else ""
        )
        return {
            "summary": (
                f"已规划：故事文本 → 角色参考图 → {shot_count} 镜头分镜"
                f"{' → 视频' if want_video else ''}{' → 配音' if want_audio else ''}"
                f"{reused_note}"
            ),
            "skills": skills,
        }

    @staticmethod
    def _pick_character_asset(
        assets: list[dict[str, Any]], instruction: str
    ) -> dict[str, Any] | None:
        """从资产摘要里挑出最适合复用的角色资产。

        匹配优先级：名称出现在指令中 → 项目内角色 → 全局角色。
        """
        characters = [
            item for item in assets if item.get("asset_type") == "character"
        ]
        if not characters:
            return None

        lowered = (instruction or "").lower()
        for item in characters:
            name = str(item.get("name") or "")
            if name and name.lower() in lowered:
                return item

        for item in characters:
            if item.get("scope") == "project":
                return item
        return characters[0]


__all__ = ["MockPlanner", "extract_shot_count", "extract_style"]
