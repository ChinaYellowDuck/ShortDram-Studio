"""Copilot Skill 的 JSON Schema 描述（暴露给 LLM 与外部 Agent）。

从 `copilot_skills.py` 抽出，保证单个文件 ≤400 行。
"""

from __future__ import annotations

from typing import Any

from app.engine import dag

#: Skill 名称常量
SKILL_INSPECT_BOARD = "inspect_board"
SKILL_BATCH_CREATE_NODES = "batch_create_nodes"
SKILL_CONNECT_NODES = "connect_nodes"
SKILL_RUN_NODES = "run_nodes"
SKILL_INSTANTIATE_ASSET = "instantiate_asset"

ALL_SKILLS: tuple[str, ...] = (
    SKILL_INSPECT_BOARD,
    SKILL_BATCH_CREATE_NODES,
    SKILL_CONNECT_NODES,
    SKILL_RUN_NODES,
    SKILL_INSTANTIATE_ASSET,
)

#: Skill 的 JSON Schema 描述（暴露给 LLM 与外部 Agent）
SKILL_SCHEMAS: dict[str, dict[str, Any]] = {
    SKILL_INSPECT_BOARD: {
        "name": SKILL_INSPECT_BOARD,
        "description": (
            "读取当前画布的节点与连线结构，并返回可复用的资产摘要"
            "（assets：本项目与全局的角色/场景/道具/音频）。"
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    SKILL_BATCH_CREATE_NODES: {
        "name": SKILL_BATCH_CREATE_NODES,
        "description": "在画布上批量创建节点，返回创建的节点 ID 列表（按输入顺序）。",
        "parameters": {
            "type": "object",
            "properties": {
                "nodes": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "node_type": {
                                "type": "string",
                                "enum": list(dag.NODE_TYPES),
                            },
                            "title": {"type": "string"},
                            "position_x": {"type": "number"},
                            "position_y": {"type": "number"},
                            "config": {"type": "object"},
                        },
                        "required": ["node_type"],
                    },
                }
            },
            "required": ["nodes"],
        },
    },
    SKILL_CONNECT_NODES: {
        "name": SKILL_CONNECT_NODES,
        "description": (
            "批量连接节点。端口必须类型兼容且不成环；单输入端口只能接一条边，"
            "ref_images 可接多条。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "edges": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source_node_id": {"type": "string"},
                            "source_handle": {"type": "string"},
                            "target_node_id": {"type": "string"},
                            "target_handle": {"type": "string"},
                        },
                        "required": [
                            "source_node_id",
                            "source_handle",
                            "target_node_id",
                            "target_handle",
                        ],
                    },
                }
            },
            "required": ["edges"],
        },
    },
    SKILL_RUN_NODES: {
        "name": SKILL_RUN_NODES,
        "description": "批量触发节点执行（返回异步 Job，前端轮询进度）。",
        "parameters": {
            "type": "object",
            "properties": {
                "node_ids": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["node_ids"],
        },
    },
    SKILL_INSTANTIATE_ASSET: {
        "name": SKILL_INSTANTIATE_ASSET,
        "description": (
            "把资产库中的角色/场景/道具/音频直接放入画布，生成「已就绪」节点"
            "（自带选中 Take 与 visual_anchor，可直接连线到下游）。"
            "优先使用 inspect_board 返回的 board.assets 中已有资产以保持角色一致性。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "asset_id": {"type": "string", "description": "资产 ID"},
                "position_x": {"type": "number"},
                "position_y": {"type": "number"},
                "title": {"type": "string", "description": "可选，默认取资产名称"},
            },
            "required": ["asset_id"],
        },
    },
}


__all__ = [
    "ALL_SKILLS",
    "SKILL_BATCH_CREATE_NODES",
    "SKILL_CONNECT_NODES",
    "SKILL_INSTANTIATE_ASSET",
    "SKILL_INSPECT_BOARD",
    "SKILL_RUN_NODES",
    "SKILL_SCHEMAS",
]
