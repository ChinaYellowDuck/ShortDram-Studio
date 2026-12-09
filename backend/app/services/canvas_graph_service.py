"""画布子服务：连线与打组（供 `CanvasService` 组合使用）。

拆分原因：`canvas_service.py` 需保持在 ≤400 行的单文件规范内，
而连线与打组是相对独立的图结构操作，单独成模块更易维护与测试。
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine import dag
from app.models import CanvasEdge, CanvasNode
from app.services.exceptions import NotFoundError, ValidationError

STALE_STATUS = "stale"


class EdgeService:
    """连线增删（含类型、单入边占用、重复与环校验）。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    # ---- 查询 ----
    def edge_specs(self, project_id: str) -> list[dag.EdgeSpec]:
        """把项目内全部连线映射为领域视图。"""
        edges = self.db.scalars(
            select(CanvasEdge).where(CanvasEdge.project_id == project_id)
        ).all()
        return [
            dag.EdgeSpec(
                source_node_id=edge.source_node_id,
                source_handle=edge.source_handle,
                target_node_id=edge.target_node_id,
                target_handle=edge.target_handle,
            )
            for edge in edges
        ]

    def node_types(self, project_id: str) -> dict[str, str]:
        rows = self.db.execute(
            select(CanvasNode.id, CanvasNode.node_type).where(CanvasNode.project_id == project_id)
        ).all()
        return {row[0]: row[1] for row in rows}

    def list_edges(self, project_id: str) -> Sequence[CanvasEdge]:
        return list(
            self.db.scalars(
                select(CanvasEdge)
                .where(CanvasEdge.project_id == project_id)
                .order_by(CanvasEdge.created_at.asc())
            ).all()
        )

    # ---- 写入 ----
    def add_edge(
        self,
        project_id: str,
        source_node_id: str,
        source_handle: str,
        target_node_id: str,
        target_handle: str,
        *,
        existing: list[dag.EdgeSpec] | None = None,
        node_types: dict[str, str] | None = None,
    ) -> CanvasEdge:
        """校验并落库一条连线（调用方负责事务与标脏）。"""
        spec = dag.EdgeSpec(
            source_node_id=source_node_id,
            source_handle=source_handle,
            target_node_id=target_node_id,
            target_handle=target_handle,
        )
        specs = existing if existing is not None else self.edge_specs(project_id)
        types = node_types if node_types is not None else self.node_types(project_id)
        data_type = dag.validate_connection(types, spec, specs)

        edge = CanvasEdge(
            project_id=project_id,
            source_node_id=spec.source_node_id,
            source_handle=spec.source_handle,
            target_node_id=spec.target_node_id,
            target_handle=spec.target_handle,
            data_type=data_type,
        )
        self.db.add(edge)
        self.db.flush()
        specs.append(spec)
        return edge

    def get_edge(self, project_id: str, edge_id: str) -> CanvasEdge:
        edge = self.db.get(CanvasEdge, edge_id)
        if edge is None or edge.project_id != project_id:
            raise NotFoundError(f"连线不存在：{edge_id}")
        return edge

    def purge_edges_of(self, project_id: str, node_ids: set[str]) -> int:
        """删除与给定节点相连的全部边，返回删除条数。"""
        if not node_ids:
            return 0
        edges = self.db.scalars(
            select(CanvasEdge).where(
                CanvasEdge.project_id == project_id,
                CanvasEdge.source_node_id.in_(node_ids)
                | CanvasEdge.target_node_id.in_(node_ids),
            )
        ).all()
        count = 0
        for edge in edges:
            self.db.delete(edge)
            count += 1
        return count

    def pick_compatible_handle(
        self, node_type: str, target_node_type: str, node_types: dict[str, str]
    ) -> str:
        """按源节点输出类型，挑选目标节点第一个兼容输入端口。"""
        source_output = dag.output_handles(node_type)[0]
        source_type = dag.output_data_type(node_type, source_output)
        for handle in dag.input_handles(target_node_type):
            expected = dag.input_data_type(target_node_type, handle)
            if dag.is_type_compatible(source_type, expected):
                return handle
        raise ValidationError(
            f"{node_type} 节点没有可连接到 {target_node_type} 的兼容端口"
        )


class GroupService:
    """打组 / 解组。"""

    def __init__(self, db: Session, edges: EdgeService | None = None) -> None:
        self.db = db
        self.edges = edges or EdgeService(db)

    def create_group(
        self,
        project_id: str,
        nodes: Sequence[CanvasNode],
        *,
        title: str,
        padding: float,
    ) -> CanvasNode:
        """按子节点包围盒创建 group 容器并接管子节点（调用方负责事务）。"""
        if any(node.node_type == dag.CONTAINER_NODE_TYPE for node in nodes):
            raise ValidationError("不能对分组容器再次打组")

        min_x = min(node.position_x for node in nodes) - padding
        min_y = min(node.position_y for node in nodes) - padding
        max_x = max(node.position_x + (node.width or 280) for node in nodes) + padding
        max_y = max(node.position_y + (node.height or 200) for node in nodes) + padding

        group = CanvasNode(
            project_id=project_id,
            node_type=dag.CONTAINER_NODE_TYPE,
            title=title or "新建分组",
            position_x=min_x,
            position_y=min_y,
            width=max(max_x - min_x, 160.0),
            height=max(max_y - min_y, 120.0),
            config={},
            output={},
            z_index=min(node.z_index for node in nodes) - 1,
        )
        self.db.add(group)
        self.db.flush()

        for node in nodes:
            node.parent_group_id = group.id
        self.db.flush()
        return group

    def ungroup(self, project_id: str, group: CanvasNode, *, keep_group_node: bool) -> None:
        """解组：子节点回到顶层，默认删除容器（调用方负责事务）。"""
        children = self.db.scalars(
            select(CanvasNode).where(
                CanvasNode.project_id == project_id,
                CanvasNode.parent_group_id == group.id,
            )
        ).all()
        for child in children:
            child.parent_group_id = None
        if keep_group_node:
            group.title = f"{group.title}（已解组）"
        else:
            self.edges.purge_edges_of(project_id, {group.id})
            self.db.delete(group)
        self.db.flush()


__all__ = ["EdgeService", "GroupService"]
