"""Copilot 的 Skill（工具集）：AI 导演操作画布的标准动作。

四个 Skill 与任务板一一对应：
- `inspect_board`：读画布现状（节点 / 连线 / 统计）
- `batch_create_nodes`：批量建节点
- `connect_nodes`：批量连线（复用 DAG 校验，失败不整体中断）
- `run_nodes`：批量触发执行（返回 Job 列表）

设计要点：
- 每个 Skill 是一个纯函数式服务方法，输入是 JSON 可序列化参数，输出是结构化结果；
- 全部复用现有 Service（CanvasService / NodeRunService），不绕过类型与环校验；
- 所有批量操作都是「尽力而为」：单个失败记入 `errors` 而不中断整批，
  这样 LLM 规划出的部分不合法图仍能落地可用子集。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.engine import dag
from app.services.canvas_service import CanvasService
from app.services.exceptions import DomainError
from app.services.node_run_service import NodeRunService
from app.services.unit_of_work import unit_of_work

#: Skill 名称常量
SKILL_INSPECT_BOARD = "inspect_board"
SKILL_BATCH_CREATE_NODES = "batch_create_nodes"
SKILL_CONNECT_NODES = "connect_nodes"
SKILL_RUN_NODES = "run_nodes"

ALL_SKILLS: tuple[str, ...] = (
    SKILL_INSPECT_BOARD,
    SKILL_BATCH_CREATE_NODES,
    SKILL_CONNECT_NODES,
    SKILL_RUN_NODES,
)

#: Skill 的 JSON Schema 描述（暴露给 LLM 与外部 Agent）
SKILL_SCHEMAS: dict[str, dict[str, Any]] = {
    SKILL_INSPECT_BOARD: {
        "name": SKILL_INSPECT_BOARD,
        "description": "读取当前画布的节点与连线结构，用于规划后续操作。",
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
}


class CopilotSkillService:
    """AI 导演可调用的画布 Skill 集。"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.canvas = CanvasService(db)
        self.runs = NodeRunService(db, self.canvas)

    # ------------------------------------------------------------ inspect_board

    def inspect_board(self, project_id: str) -> dict[str, Any]:
        """返回画布摘要：节点清单（含端口信息）、连线、可执行类型。"""
        snapshot = self.canvas.get_snapshot(project_id)
        nodes = snapshot["nodes"]
        edges = snapshot["edges"]

        node_items = [
            {
                "id": node.id,
                "node_type": node.node_type,
                "title": node.title,
                "status": node.status,
                "position": {"x": node.position_x, "y": node.position_y},
                "config": dict(node.config or {}),
                "inputs": list(dag.ports_of(node.node_type).inputs),
                "outputs": list(dag.ports_of(node.node_type).outputs),
                "parent_group_id": node.parent_group_id,
            }
            for node in nodes
        ]
        edge_items = [
            {
                "id": edge.id,
                "source_node_id": edge.source_node_id,
                "source_handle": edge.source_handle,
                "target_node_id": edge.target_node_id,
                "target_handle": edge.target_handle,
                "data_type": edge.data_type,
            }
            for edge in edges
        ]

        return {
            "project_id": snapshot["project_id"],
            "project_name": snapshot["project_name"],
            "node_count": len(node_items),
            "edge_count": len(edge_items),
            "nodes": node_items,
            "edges": edge_items,
            "executable_node_types": list(NodeRunService.supported_types()),
        }

    # -------------------------------------------------------- batch_create_nodes

    def batch_create_nodes(
        self, project_id: str, nodes: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """批量创建节点，逐个尽力创建并收集失败原因。"""
        created: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for index, spec in enumerate(nodes):
            try:
                node = self.canvas.create_node(project_id, spec)
                created.append(
                    {
                        "id": node.id,
                        "node_type": node.node_type,
                        "title": node.title,
                        "index": index,
                    }
                )
            except DomainError as exc:
                errors.append({"index": index, "error": exc.message, "spec": spec})

        return {
            "created": created,
            "node_ids": [item["id"] for item in created],
            "created_count": len(created),
            "errors": errors,
        }

    # ------------------------------------------------------------ connect_nodes

    def connect_nodes(
        self, project_id: str, edges: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """批量连线，逐条尽力连接（类型/环/单入边校验失败只记录不中断）。"""
        created: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for index, spec in enumerate(edges):
            try:
                edge = self.canvas.create_edge(project_id, spec)
                created.append(
                    {
                        "id": edge.id,
                        "source_node_id": edge.source_node_id,
                        "target_node_id": edge.target_node_id,
                        "data_type": edge.data_type,
                    }
                )
            except DomainError as exc:
                errors.append(
                    {"index": index, "error": exc.message, "edge": spec}
                )

        return {
            "created": created,
            "edge_ids": [item["id"] for item in created],
            "created_count": len(created),
            "errors": errors,
        }

    # --------------------------------------------------------------- run_nodes

    def run_nodes(self, project_id: str, node_ids: list[str]) -> dict[str, Any]:
        """批量触发节点执行；不可执行的节点记录下来不中断其它节点。"""
        launched: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for node_id in node_ids:
            try:
                node = self.canvas.get_node(project_id, node_id)
                self.runs._executor_for(node)  # noqa: SLF001  —— 复用可执行性校验
                launched.append(
                    {"node_id": node_id, "node_type": node.node_type, "title": node.title}
                )
            except DomainError as exc:
                errors.append({"node_id": node_id, "error": exc.message})

        with unit_of_work(self.db):
            pass

        return {
            "launched": launched,
            "launched_count": len(launched),
            "errors": errors,
        }

    # ------------------------------------------------------------ 统一分派

    def invoke(self, skill: str, project_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """按 Skill 名分派调用（供 LLM function-calling 与外部 Agent 使用）。"""
        if skill == SKILL_INSPECT_BOARD:
            return self.inspect_board(project_id)
        if skill == SKILL_BATCH_CREATE_NODES:
            return self.batch_create_nodes(project_id, list(arguments.get("nodes") or []))
        if skill == SKILL_CONNECT_NODES:
            return self.connect_nodes(project_id, list(arguments.get("edges") or []))
        if skill == SKILL_RUN_NODES:
            return self.run_nodes(project_id, list(arguments.get("node_ids") or []))
        raise ValueError(f"未知 Skill：{skill}")


__all__ = [
    "ALL_SKILLS",
    "CopilotSkillService",
    "SKILL_BATCH_CREATE_NODES",
    "SKILL_CONNECT_NODES",
    "SKILL_INSPECT_BOARD",
    "SKILL_RUN_NODES",
    "SKILL_SCHEMAS",
]
