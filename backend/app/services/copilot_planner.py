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

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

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

        # 2) 角色参考图
        nodes.append(
            {
                "node_type": "image",
                "title": "角色参考图",
                "position_x": 420,
                "position_y": 0,
                "config": {"prompt": f"{style} 主角定妆照，三视图参考", "aspect_ratio": "9:16"},
            }
        )
        edges.append(
            {
                "source_node_id": "$0",
                "source_handle": "text_out",
                "target_node_id": "$1",
                "target_handle": "prompt_in",
            }
        )

        # 3) 脚本分镜
        script_index = len(nodes)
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
                "source_node_id": "$0",
                "source_handle": "text_out",
                "target_node_id": f"${script_index}",
                "target_handle": "text_in",
            }
        )

        # 4) 每条镜头：视频（+ 可选配音）
        for index in range(shot_count):
            column_x = 1260
            row_y = index * 240
            video_index = len(nodes)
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
                    "source_node_id": "$1",
                    "source_handle": "image_out",
                    "target_node_id": f"${video_index}",
                    "target_handle": "first_frame",
                }
            )

            if want_audio:
                audio_index = len(nodes)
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

        skills: list[dict[str, Any]] = [
            {"skill": "batch_create_nodes", "arguments": {"nodes": nodes}},
            {"skill": "connect_nodes", "arguments": {"edges": edges}},
        ]
        if want_video:
            skills.append(
                {
                    "skill": "run_nodes",
                    "arguments": {"node_ids": ["$1", f"${script_index}"]},
                }
            )

        return {
            "summary": (
                f"已规划：故事文本 → 角色参考图 → {shot_count} 镜头分镜"
                f"{' → 视频' if want_video else ''}{' → 配音' if want_audio else ''}"
            ),
            "skills": skills,
        }


__all__ = ["MockPlanner", "extract_shot_count", "extract_style"]
