"""Copilot 的 Skill（工具集）：AI 导演操作画布的标准动作。

五个 Skill 与任务板一一对应：
- `inspect_board`：读画布现状（节点 / 连线 / 统计）+ 可复用资产摘要
- `batch_create_nodes`：批量建节点
- `connect_nodes`：批量连线（复用 DAG 校验，失败不整体中断）
- `run_nodes`：批量触发执行（返回 Job 列表）
- `instantiate_asset`（v1.1）：把资产库条目直接放入画布（已就绪节点）

Schema 与名称常量定义在 `copilot_skill_defs.py`，本模块只实现行为。
设计要点：
- 每个 Skill 输入 JSON 可序列化参数，输出结构化结果；
- 全部复用现有 Service（CanvasService / NodeRunService / 资产实例化服务），
  不绕过类型与环校验；
- 批量操作「尽力而为」：单个失败记入 `errors` 而不中断整批。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.engine import dag
from app.services.asset_instantiation_service import AssetInstantiationService
from app.services.canvas_service import CanvasService
from app.services.copilot_skill_defs import (  # noqa: F401  —— 对外保持原导入路径
    ALL_SKILLS,
    SKILL_BATCH_CREATE_NODES,
    SKILL_CONNECT_NODES,
    SKILL_INSPECT_BOARD,
    SKILL_INSTANTIATE_ASSET,
    SKILL_RUN_NODES,
    SKILL_SCHEMAS,
)
from app.services.exceptions import DomainError
from app.services.node_run_service import NodeRunService
from app.services.unit_of_work import unit_of_work

#: inspect_board 返回的资产摘要上限
ASSET_SUMMARY_LIMIT = 30


class CopilotSkillService:
    """AI 导演可调用的画布 Skill 集。"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.canvas = CanvasService(db)
        self.runs = NodeRunService(db, self.canvas)
        self.assets = AssetInstantiationService(db)

    # ------------------------------------------------------------ inspect_board

    def inspect_board(self, project_id: str) -> dict[str, Any]:
        """返回画布摘要：节点清单（含端口信息）、连线、资产摘要、可执行类型。"""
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
            "assets": self.assets.asset_summary(project_id, limit=ASSET_SUMMARY_LIMIT),
            "executable_node_types": list(NodeRunService.supported_types()),
        }

    # -------------------------------------------------------- instantiate_asset

    def instantiate_asset(
        self,
        project_id: str,
        asset_id: str,
        *,
        position_x: float = 0.0,
        position_y: float = 0.0,
        title: str | None = None,
    ) -> dict[str, Any]:
        """把资产放入画布，返回新节点信息（已就绪，含选中 Take）。"""
        result = self.assets.create_from_asset(
            project_id,
            asset_id,
            position_x=position_x,
            position_y=position_y,
            title=title,
        )
        node = result.node
        return {
            "id": node.id,
            "node_id": node.id,
            "node_type": node.node_type,
            "title": node.title,
            "status": node.status,
            "take_id": result.take.id if result.take else None,
            "file_url": result.take.file_url if result.take else None,
            "asset_id": asset_id,
        }

    # -------------------------------------------------------- batch_create_nodes

    def batch_create_nodes(
        self, project_id: str, nodes: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """批量创建节点，逐个尽力创建并收集失败原因。

        v1.1：若某个条目带 `asset_id`，自动改走资产实例化（已就绪节点）。
        """
        created: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        for index, spec in enumerate(nodes):
            asset_id = spec.get("asset_id")
            try:
                if asset_id:
                    result = self.instantiate_asset(
                        project_id,
                        str(asset_id),
                        position_x=float(spec.get("position_x", 0.0)),
                        position_y=float(spec.get("position_y", 0.0)),
                        title=spec.get("title"),
                    )
                    created.append({**result, "index": index})
                else:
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
                errors.append({"index": index, "error": exc.message, "edge": spec})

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
        if skill == SKILL_INSTANTIATE_ASSET:
            return self.instantiate_asset(
                project_id,
                str(arguments.get("asset_id") or ""),
                position_x=float(arguments.get("position_x") or 0.0),
                position_y=float(arguments.get("position_y") or 0.0),
                title=arguments.get("title"),
            )
        raise ValueError(f"未知 Skill：{skill}")


__all__ = [
    "ALL_SKILLS",
    "ASSET_SUMMARY_LIMIT",
    "CopilotSkillService",
    "SKILL_BATCH_CREATE_NODES",
    "SKILL_CONNECT_NODES",
    "SKILL_INSTANTIATE_ASSET",
    "SKILL_INSPECT_BOARD",
    "SKILL_RUN_NODES",
    "SKILL_SCHEMAS",
]
