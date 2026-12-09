"""画布 Service：节点 / 连线的持久化编排与 DAG 规则落地。

分层约定：
- 只抛 `DomainError` 子类，不感知 HTTP；
- 多步写入走 `unit_of_work`，子步骤 `flush()`，顶层 `commit()`；
- DAG 规则委托 `app.engine.dag`（纯领域），图结构细节委托
  `canvas_graph_service`（EdgeService / GroupService）。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.engine import dag
from app.models import CanvasNode, Project
from app.services.canvas_graph_service import EdgeService, GroupService
from app.services.exceptions import ConflictError, NotFoundError, ValidationError
from app.services.unit_of_work import unit_of_work

STALE_STATUS = "stale"
NODE_LABELS: dict[str, str] = {
    "text": "文本",
    "image": "图片",
    "video": "视频",
    "audio": "音频",
    "script": "脚本",
    "group": "分组",
}
DEFAULT_NODE_SIZE: dict[str, tuple[float, float]] = {
    "text": (280.0, 200.0),
    "image": (300.0, 320.0),
    "video": (320.0, 360.0),
    "audio": (280.0, 180.0),
    "script": (340.0, 300.0),
    "group": (480.0, 360.0),
}


class CanvasService:
    """画布读写与图结构变更。"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.edges = EdgeService(db)
        self.groups = GroupService(db, self.edges)

    # ================================================================ 读取

    def _project(self, project_id: str) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise NotFoundError(f"项目不存在：{project_id}")
        return project

    def get_snapshot(self, project_id: str) -> dict[str, Any]:
        """返回项目 + 全部节点（含 takes）+ 全部连线。"""
        project = self._project(project_id)
        nodes = list(
            self.db.scalars(
                select(CanvasNode)
                .where(CanvasNode.project_id == project_id)
                .options(selectinload(CanvasNode.takes))
                .order_by(CanvasNode.z_index.asc(), CanvasNode.created_at.asc())
            ).all()
        )
        return {
            "project_id": project.id,
            "project_name": project.name,
            "viewport": dict(project.viewport or {}),
            "nodes": nodes,
            "edges": self.edges.list_edges(project_id),
        }

    def get_node(self, project_id: str, node_id: str) -> CanvasNode:
        node = self.db.get(CanvasNode, node_id)
        if node is None or node.project_id != project_id:
            raise NotFoundError(f"节点不存在：{node_id}")
        return node

    def list_nodes(self, project_id: str, node_ids: Sequence[str]) -> list[CanvasNode]:
        if not node_ids:
            return []
        return list(
            self.db.scalars(
                select(CanvasNode).where(
                    CanvasNode.project_id == project_id, CanvasNode.id.in_(list(node_ids))
                )
            ).all()
        )

    # ================================================================ 节点写

    def create_node(self, project_id: str, payload: dict[str, Any]) -> CanvasNode:
        """新建节点。"""
        self._project(project_id)
        node_type = payload.get("node_type")
        dag.ports_of(node_type)

        parent_group_id = payload.get("parent_group_id")
        if parent_group_id is not None:
            parent = self.get_node(project_id, parent_group_id)
            if parent.node_type != dag.CONTAINER_NODE_TYPE:
                raise ValidationError("父节点必须是分组容器（group）")

        default_w, default_h = DEFAULT_NODE_SIZE[node_type]
        with unit_of_work(self.db):
            node = CanvasNode(
                project_id=project_id,
                node_type=node_type,
                title=payload.get("title") or NODE_LABELS.get(node_type, node_type),
                position_x=payload.get("position_x", 0.0),
                position_y=payload.get("position_y", 0.0),
                width=payload.get("width") or default_w,
                height=payload.get("height") or default_h,
                parent_group_id=parent_group_id,
                config=dict(payload.get("config") or {}),
                output={},
                z_index=payload.get("z_index", 0),
            )
            self.db.add(node)
            self.db.flush()
        self.db.refresh(node)
        return node

    def update_node(self, project_id: str, node_id: str, changes: dict[str, Any]) -> CanvasNode:
        """局部更新节点；上游内容类字段变化时自动标脏下游。"""
        node = self.get_node(project_id, node_id)
        payload = {key: value for key, value in changes.items() if value is not None}

        if "node_type" in payload and payload["node_type"] != node.node_type:
            dag.ports_of(payload["node_type"])
            self._assert_type_change_compatible(project_id, node, payload["node_type"])

        with unit_of_work(self.db):
            for field, value in payload.items():
                setattr(node, field, value)
            self.db.flush()
            if self._affects_downstream(payload):
                self.mark_downstream_stale(project_id, node_id)
        self.db.refresh(node)
        return node

    def move_nodes(self, project_id: str, positions: Sequence[dict[str, Any]]) -> list[CanvasNode]:
        """批量移动节点坐标（不触发标脏）。"""
        node_map = {
            node.id: node for node in self.list_nodes(project_id, [p["id"] for p in positions])
        }
        missing = [p["id"] for p in positions if p["id"] not in node_map]
        if missing:
            raise NotFoundError("节点不存在", details={"missing": missing})

        with unit_of_work(self.db):
            for position in positions:
                node = node_map[position["id"]]
                node.position_x = position["position_x"]
                node.position_y = position["position_y"]
            self.db.flush()
        return [node_map[p["id"]] for p in positions]

    def delete_node(self, project_id: str, node_id: str) -> dict[str, int]:
        """删除节点，级联清理相连边并标脏其下游。"""
        node = self.get_node(project_id, node_id)
        specs = self.edges.edge_specs(project_id)
        targets = [spec.target_node_id for spec in specs if spec.source_node_id == node_id]

        with unit_of_work(self.db):
            removed = self.edges.purge_edges_of(project_id, {node_id})
            self.db.delete(node)
            self.db.flush()
            self.mark_nodes_stale(project_id, targets)
        return {"removed_edges": removed, "removed_nodes": 1}

    def delete_nodes(self, project_id: str, node_ids: Iterable[str]) -> dict[str, int]:
        """批量删除节点。"""
        ids = list(dict.fromkeys(node_ids))
        nodes = self.list_nodes(project_id, ids)
        if not nodes:
            raise NotFoundError("待删除的节点均不存在")

        specs = self.edges.edge_specs(project_id)
        targets = [s.target_node_id for s in specs if s.source_node_id in set(ids)]
        with unit_of_work(self.db):
            removed = self.edges.purge_edges_of(project_id, set(ids))
            for node in nodes:
                self.db.delete(node)
            self.db.flush()
            self.mark_nodes_stale(project_id, [t for t in targets if t not in set(ids)])
        return {"removed_edges": removed, "removed_nodes": len(nodes)}

    def duplicate_node(self, project_id: str, node_id: str, payload: dict[str, Any]) -> CanvasNode:
        """复制节点分支（裂变抽卡）。

        默认复刻原节点全部入边；给出 `target_node_id` 时把副本接到该节点指定端口。
        """
        source = self.get_node(project_id, node_id)
        offset_x = payload.get("offset_x", 48.0)
        offset_y = payload.get("offset_y", 48.0)
        target_node_id = payload.get("target_node_id")
        target_handle = payload.get("target_handle")

        specs = self.edges.edge_specs(project_id)
        node_types = self.edges.node_types(project_id)
        source_output = dag.output_handles(source.node_type)[0]

        with unit_of_work(self.db):
            clone = CanvasNode(
                project_id=project_id,
                node_type=source.node_type,
                title=f"{source.title} 副本",
                position_x=source.position_x + offset_x,
                position_y=source.position_y + offset_y,
                width=source.width,
                height=source.height,
                parent_group_id=source.parent_group_id,
                config=dict(source.config or {}),
                output=dict(source.output or {}),
                status=source.status,
                z_index=source.z_index,
            )
            self.db.add(clone)
            self.db.flush()
            node_types[clone.id] = clone.node_type

            if target_node_id is not None:
                handle = target_handle or self._pick_handle(
                    source.node_type, target_node_id, project_id
                )
                self.edges.add_edge(
                    project_id,
                    clone.id,
                    source_output,
                    target_node_id,
                    handle,
                    existing=specs,
                    node_types=node_types,
                )
            else:
                for spec in specs:
                    if spec.target_node_id != node_id:
                        continue
                    self.edges.add_edge(
                        project_id,
                        spec.source_node_id,
                        spec.source_handle,
                        clone.id,
                        spec.target_handle,
                        existing=specs,
                        node_types=node_types,
                    )
            self.db.flush()
        self.db.refresh(clone)
        return clone

    # ================================================================ 连线

    def create_edge(self, project_id: str, payload: dict[str, Any]) -> Any:
        """新建连线（端口类型 / 单入边占用 / 重复 / 环 全量校验）。"""
        self._project(project_id)
        with unit_of_work(self.db):
            edge = self.edges.add_edge(
                project_id,
                payload["source_node_id"],
                payload["source_handle"],
                payload["target_node_id"],
                payload["target_handle"],
            )
            # 目标节点的输入集合发生变化：目标自身与其下游都需要重算
            self.mark_subtree_stale(project_id, payload["target_node_id"])
        self.db.refresh(edge)
        return edge

    def delete_edge(self, project_id: str, edge_id: str) -> str:
        """删除连线并标脏原下游节点，返回该下游节点 ID。"""
        edge = self.edges.get_edge(project_id, edge_id)
        target_id = edge.target_node_id
        with unit_of_work(self.db):
            self.db.delete(edge)
            self.db.flush()
            self.mark_subtree_stale(project_id, target_id)
        return target_id

    # ================================================================ 打组

    def create_group(self, project_id: str, payload: dict[str, Any]) -> CanvasNode:
        """打组：用 group 容器包裹子集，按子节点包围盒定位。"""
        self._project(project_id)
        node_ids = list(dict.fromkeys(payload["node_ids"]))
        nodes = self.list_nodes(project_id, node_ids)
        if len(nodes) != len(node_ids):
            found = {node.id for node in nodes}
            raise NotFoundError(
                "部分节点不存在", details={"missing": sorted(set(node_ids) - found)}
            )
        with unit_of_work(self.db):
            group = self.groups.create_group(
                project_id,
                nodes,
                title=payload.get("title") or "新建分组",
                padding=payload.get("padding", 48.0),
            )
        self.db.refresh(group)
        return group

    def ungroup(self, project_id: str, group_id: str, *, keep_group_node: bool = False) -> None:
        """解组：子节点回到顶层，默认删除 group 容器。"""
        group = self.get_node(project_id, group_id)
        if group.node_type != dag.CONTAINER_NODE_TYPE:
            raise ValidationError("目标节点不是分组容器")
        with unit_of_work(self.db):
            self.groups.ungroup(project_id, group, keep_group_node=keep_group_node)

    # ================================================================ 标脏

    def mark_downstream_stale(self, project_id: str, node_id: str) -> list[str]:
        """把 node_id 的全部下游节点置为 stale（不含自身）。"""
        specs = self.edges.edge_specs(project_id)
        return self.mark_nodes_stale(project_id, dag.descendants(node_id, specs))

    def mark_subtree_stale(self, project_id: str, node_id: str) -> list[str]:
        """把 node_id 自身与其全部下游置为 stale（输入集合变化时使用）。"""
        specs = self.edges.edge_specs(project_id)
        affected = dag.descendants(node_id, specs) | {node_id}
        return self.mark_nodes_stale(project_id, affected)

    def mark_nodes_stale(self, project_id: str, node_ids: Iterable[str]) -> list[str]:
        """批量置 stale（跳过运行中节点，幂等）。"""
        ids = set(node_ids)
        if not ids:
            return []
        updated: list[str] = []
        for node in self.list_nodes(project_id, list(ids)):
            if node.status == "running" or node.status == STALE_STATUS:
                continue
            node.status = STALE_STATUS
            updated.append(node.id)
        return updated

    # ================================================================ 内部

    @staticmethod
    def _affects_downstream(payload: dict[str, Any]) -> bool:
        """判断本次更新是否属于「上游内容变化」，需要标脏下游。

        仅改动坐标 / 尺寸 / 标题样式等纯展示字段不影响生成结果。
        """
        return any(field in payload for field in ("config", "output", "node_type"))

    def _pick_handle(self, source_node_type: str, target_node_id: str, project_id: str) -> str:
        """为源节点挑选目标节点第一个兼容输入端口。"""
        target = self.get_node(project_id, target_node_id)
        return self.edges.pick_compatible_handle(
            source_node_type, target.node_type, self.edges.node_types(project_id)
        )

    def _assert_type_change_compatible(
        self, project_id: str, node: CanvasNode, new_type: str
    ) -> None:
        """改类型后，已有入/出边的端口必须仍存在且类型兼容。"""
        specs = self.edges.edge_specs(project_id)
        node_types = self.edges.node_types(project_id)
        new_ports = dag.ports_of(new_type)

        for spec in specs:
            if spec.target_node_id == node.id:
                expected = new_ports.inputs.get(spec.target_handle)
                if expected is None:
                    raise ConflictError(
                        f"无法改为 {new_type}：入边端口 {spec.target_handle} 不存在"
                    )
                source_type = node_types.get(spec.source_node_id, "text")
                source_out = dag.output_data_type(source_type, spec.source_handle)
                if not dag.is_type_compatible(source_out, expected):
                    raise ConflictError(
                        f"无法改为 {new_type}：入边类型 {source_out} 与端口 {expected} 不兼容"
                    )
            elif spec.source_node_id == node.id and spec.source_handle not in new_ports.outputs:
                raise ConflictError(
                    f"无法改为 {new_type}：出边端口 {spec.source_handle} 不存在"
                )


__all__ = ["CanvasService", "DEFAULT_NODE_SIZE", "NODE_LABELS", "STALE_STATUS"]
