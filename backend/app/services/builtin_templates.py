"""内置工作流模板的快照定义。

从 `workflow_template_service.py` 抽出，保持单文件 ≤400 行规范。
快照格式：`{"nodes": [...], "edges": [...]}`，连线用**模板内索引**引用节点。
"""

from __future__ import annotations

from typing import Any

#: 内置模板名（用于幂等写入与防删）
BUILTIN_NAMES: tuple[str, ...] = (
    "角色三视图定妆流",
    "四镜头短剧分镜生视频流",
    "小说改编短剧全流程",
)


def _character_sheet_snapshot() -> dict[str, Any]:
    """角色三视图定妆流：文本 → 正面/侧面定妆 → 合成三视图。"""
    nodes = [
        {
            "node_type": "text",
            "title": "角色设定",
            "position_x": 0,
            "position_y": 0,
            "config": {"text": "女主角：25 岁，短发，冷静克制，米色风衣"},
        },
        {
            "node_type": "image",
            "title": "正面定妆",
            "position_x": 380,
            "position_y": 0,
            "config": {"prompt": "角色正面定妆照，三视图风格", "aspect_ratio": "9:16"},
        },
        {
            "node_type": "image",
            "title": "侧面参考",
            "position_x": 380,
            "position_y": 380,
            "config": {"prompt": "角色侧面参考，三视图风格", "aspect_ratio": "9:16"},
        },
        {
            "node_type": "image",
            "title": "合成三视图",
            "position_x": 760,
            "position_y": 160,
            "config": {"prompt": "正侧背三视图合成，统一光线与比例", "aspect_ratio": "16:9"},
        },
    ]
    edges = [
        {"source_index": 0, "source_handle": "text_out", "target_index": 1,
         "target_handle": "prompt_in"},
        {"source_index": 0, "source_handle": "text_out", "target_index": 2,
         "target_handle": "prompt_in"},
        {"source_index": 1, "source_handle": "image_out", "target_index": 3,
         "target_handle": "ref_images"},
        {"source_index": 2, "source_handle": "image_out", "target_index": 3,
         "target_handle": "ref_images"},
    ]
    return {"nodes": nodes, "edges": edges}


def _storyboard_snapshot() -> dict[str, Any]:
    """四镜头短剧分镜生视频流：文本 → 脚本 → 4×(图片 → 视频)。"""
    nodes: list[dict[str, Any]] = [
        {
            "node_type": "text",
            "title": "故事梗概",
            "position_x": 0,
            "position_y": 0,
            "config": {"text": "深夜，她推开那扇门，门外站着十年前的人。"},
        },
        {
            "node_type": "script",
            "title": "四镜头分镜",
            "position_x": 360,
            "position_y": 0,
            "config": {"shot_count": 4, "style": "悬疑反转短剧"},
        },
    ]
    edges: list[dict[str, Any]] = [
        {"source_index": 0, "source_handle": "text_out", "target_index": 1,
         "target_handle": "text_in"}
    ]

    for index in range(4):
        column_x = 740
        row_y = index * 420
        image_index = len(nodes)
        nodes.append(
            {
                "node_type": "image",
                "title": f"镜头{index + 1}·首帧",
                "position_x": column_x,
                "position_y": row_y,
                "config": {"prompt": f"镜头{index + 1} 首帧画面", "aspect_ratio": "9:16"},
            }
        )
        video_index = len(nodes)
        nodes.append(
            {
                "node_type": "video",
                "title": f"镜头{index + 1}·视频",
                "position_x": column_x + 380,
                "position_y": row_y,
                "config": {
                    "prompt": f"镜头{index + 1}",
                    "aspect_ratio": "9:16",
                    "duration": 5,
                    "camera": "推镜",
                },
            }
        )
        edges.append(
            {"source_index": 1, "source_handle": "shots_out", "target_index": image_index,
             "target_handle": "prompt_in"}
        )
        edges.append(
            {"source_index": image_index, "source_handle": "image_out",
             "target_index": video_index, "target_handle": "first_frame"}
        )

    return {"nodes": nodes, "edges": edges}


def _novel_pipeline_snapshot() -> dict[str, Any]:
    """小说改编短剧全流程（v1.1-2）：小说原文 → 剧本改编 → 人物/资产/分镜。

    共 5 个节点、5 条连线：原文文本直出 → 剧本改编文本；
    剧本改编并行喂给 人物提示词 / 资产提示词 / 分镜脚本 三个文本与脚本节点。
    """
    return {
        "nodes": [
            {
                "node_type": "text",
                "title": "小说原文",
                "position_x": 0,
                "position_y": 0,
                "config": {
                    "text": "林夏推开天台的门。顾言站在栏杆边，风把他的风衣吹得猎猎作响。"
                    "“你终于来了。”他没有回头。",
                    "action": "passthrough",
                },
            },
            {
                "node_type": "text",
                "title": "剧本改编",
                "position_x": 380,
                "position_y": 0,
                "config": {
                    "text": "",
                    "action": "novel_to_script",
                    "style": "悬疑反转短剧",
                    "episode_count": 1,
                    "target_duration_sec": 90,
                },
            },
            {
                "node_type": "text",
                "title": "人物提示词",
                "position_x": 780,
                "position_y": -260,
                "config": {
                    "text": "",
                    "action": "extract_characters",
                    "style": "悬疑反转短剧",
                },
            },
            {
                "node_type": "text",
                "title": "资产提示词",
                "position_x": 780,
                "position_y": 120,
                "config": {
                    "text": "",
                    "action": "extract_assets",
                    "style": "悬疑反转短剧",
                },
            },
            {
                "node_type": "script",
                "title": "分镜脚本",
                "position_x": 780,
                "position_y": 480,
                "config": {"shot_count": 4, "style": "悬疑反转短剧"},
            },
        ],
        "edges": [
            {
                "source_index": 0,
                "source_handle": "text_out",
                "target_index": 1,
                "target_handle": "text_in",
            },
            {
                "source_index": 1,
                "source_handle": "text_out",
                "target_index": 2,
                "target_handle": "text_in",
            },
            {
                "source_index": 1,
                "source_handle": "text_out",
                "target_index": 3,
                "target_handle": "text_in",
            },
            {
                "source_index": 1,
                "source_handle": "text_out",
                "target_index": 4,
                "target_handle": "text_in",
            },
        ],
    }


BUILTIN_TEMPLATE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "角色三视图定妆流",
        "description": "文本设定 → 正面/侧面定妆 → 合成三视图，保证跨镜头角色一致性。",
        "category": "character",
        "graph_snapshot": _character_sheet_snapshot(),
    },
    {
        "name": "四镜头短剧分镜生视频流",
        "description": "故事梗概 → 脚本拆 4 镜 → 每镜首帧图 + 运镜视频，最小可用的短剧开场流水线。",
        "category": "storyboard",
        "graph_snapshot": _storyboard_snapshot(),
    },
    {
        "name": "小说改编短剧全流程",
        "description": (
            "小说原文 → 短剧剧本 → 并行提炼人物提示词 / 资产提示词 / 分镜脚本，"
            "5 节点 4 连线。"
        ),
        "category": "novel",
        "graph_snapshot": _novel_pipeline_snapshot(),
    },
)


__all__ = ["BUILTIN_NAMES", "BUILTIN_TEMPLATE_SPECS"]
