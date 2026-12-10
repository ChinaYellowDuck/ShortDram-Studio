"""工作流模板服务：保存、列举、应用、内置模板。

设计要点：
- 模板用**模板内索引**（0,1,2…）表示连线，避免依赖原画布节点 ID；
- 保存时坐标归一化到左上角 (0,0) 起，应用时再按偏移重新定位；
- 应用时逐节点/逐边尽力创建（复用 DAG 校验），失败项记入 errors 而不中断；
- 内置 2 个模板在首次访问时惰性写入，`is_builtin=True` 且不可删除。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CanvasEdge, CanvasNode, Project, WorkflowTemplate
from app.services.builtin_templates import (  # noqa: F401  —— BUILTIN_NAMES 对外导出
    BUILTIN_NAMES,
    BUILTIN_TEMPLATE_SPECS,
)
from app.services.canvas_service import CanvasService
from app.services.exceptions import NotFoundError, ValidationError
from app.services.unit_of_work import unit_of_work


def _normalize(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把节点坐标平移到左上角为 (0,0)。"""
    if not nodes:
        return nodes
    min_x = min(node["position_x"] for node in nodes)
    min_y = min(node["position_y"] for node in nodes)
    return [
        {
            **node,
            "position_x": node["position_x"] - min_x,
            "position_y": node["position_y"] - min_y,
        }
        for node in nodes
    ]


class WorkflowTemplateService:
    """模板 CRUD 与应用。"""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.canvas = CanvasService(db)

    # ---------------------------------------------------------------- 查询
    def ensure_builtin_templates(self) -> int:
        """惰性写入内置模板，返回新增数量。"""
        existing = {
            row[0]
            for row in self.db.execute(
                select(WorkflowTemplate.name).where(WorkflowTemplate.is_builtin.is_(True))
            ).all()
        }
        created = 0
        for spec in BUILTIN_TEMPLATE_SPECS:
            if spec["name"] in existing:
                continue
            self.db.add(
                WorkflowTemplate(
                    name=spec["name"],
                    description=spec["description"],
                    category=spec["category"],
                    graph_snapshot=spec["graph_snapshot"],
                    is_builtin=True,
                )
            )
            created += 1
        if created:
            self.db.commit()
        return created

    def list_templates(
        self, *, category: str | None = None, keyword: str | None = None
    ) -> list[WorkflowTemplate]:
        self.ensure_builtin_templates()
        stmt = select(WorkflowTemplate)
        if category:
            stmt = stmt.where(WorkflowTemplate.category == category)
        if keyword:
            stmt = stmt.where(WorkflowTemplate.name.ilike(f"%{keyword.strip()}%"))
        stmt = stmt.order_by(
            WorkflowTemplate.is_builtin.desc(), WorkflowTemplate.created_at.asc()
        )
        return list(self.db.scalars(stmt).all())

    def get_template(self, template_id: str) -> WorkflowTemplate:
        template = self.db.get(WorkflowTemplate, template_id)
        if template is None:
            raise NotFoundError(f"模板不存在：{template_id}")
        return template

    @staticmethod
    def snapshot_counts(template: WorkflowTemplate) -> tuple[int, int]:
        snapshot = template.graph_snapshot or {}
        return len(snapshot.get("nodes") or []), len(snapshot.get("edges") or [])

    def template_node_count(self, template_id: str) -> tuple[int, int]:
        return self.snapshot_counts(self.get_template(template_id))

    # ---------------------------------------------------------------- 保存
    def save_from_canvas(
        self,
        project_id: str,
        *,
        name: str,
        description: str | None = None,
        category: str = "custom",
        source: str = "group",
        group_id: str | None = None,
        node_ids: list[str] | None = None,
        include_edges: bool = True,
    ) -> WorkflowTemplate:
        snapshot = self.canvas.get_snapshot(project_id)
        all_nodes: list[CanvasNode] = snapshot["nodes"]
        all_edges: list[CanvasEdge] = snapshot["edges"]

        selected = self._select_nodes(
            project_id, all_nodes, source=source, group_id=group_id, node_ids=node_ids
        )

        index_of = {node.id: index for index, node in enumerate(selected)}
        node_specs = _normalize(
            [
                {
                    "node_type": node.node_type,
                    "title": node.title,
                    "position_x": node.position_x,
                    "position_y": node.position_y,
                    "config": dict(node.config or {}),
                }
                for node in selected
            ]
        )

        edge_specs: list[dict[str, Any]] = []
        if include_edges:
            for edge in all_edges:
                if edge.source_node_id not in index_of or edge.target_node_id not in index_of:
                    continue
                edge_specs.append(
                    {
                        "source_index": index_of[edge.source_node_id],
                        "source_handle": edge.source_handle,
                        "target_index": index_of[edge.target_node_id],
                        "target_handle": edge.target_handle,
                    }
                )

        with unit_of_work(self.db):
            template = WorkflowTemplate(
                name=name.strip(),
                description=description,
                category=category,
                graph_snapshot={"nodes": node_specs, "edges": edge_specs},
                is_builtin=False,
            )
            self.db.add(template)
            self.db.flush()
        self.db.refresh(template)
        return template

    def _select_nodes(
        self,
        project_id: str,
        all_nodes: list[CanvasNode],
        *,
        source: str,
        group_id: str | None,
        node_ids: list[str] | None,
    ) -> list[CanvasNode]:
        """按保存来源挑出要写进模板的节点。"""
        if source == "group":
            if not group_id:
                raise ValidationError("source=group 时必须提供 group_id")
            group = self.canvas.get_node(project_id, group_id)
            selected = [node for node in all_nodes if node.parent_group_id == group.id]
            if not selected:
                raise ValidationError("该分组内没有节点，无法保存为模板")
            return selected

        if source == "nodes":
            if not node_ids:
                raise ValidationError("source=nodes 时必须提供 node_ids")
            wanted = set(node_ids)
            selected = [node for node in all_nodes if node.id in wanted]
            if not selected:
                raise ValidationError("指定的节点都不存在")
            return selected

        if source == "canvas":
            if not all_nodes:
                raise ValidationError("画布为空，无法保存为模板")
            return list(all_nodes)

        raise ValidationError(f"不支持的保存来源：{source}")

    def delete_template(self, template_id: str) -> None:
        template = self.get_template(template_id)
        if template.is_builtin:
            raise ValidationError("内置模板不可删除")
        with unit_of_work(self.db):
            self.db.delete(template)
            self.db.flush()

    # ---------------------------------------------------------------- 应用
    def apply_to_canvas(
        self,
        project_id: str,
        template_id: str,
        *,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
    ) -> dict[str, Any]:
        """把模板实例化到已有画布。"""
        template = self.get_template(template_id)
        snapshot = template.graph_snapshot or {}
        node_specs = snapshot.get("nodes") or []
        edge_specs = snapshot.get("edges") or []

        # 避免与现有节点重叠：默认在画布内容右侧放置
        base_x = 0.0
        if offset_x == 0.0:
            existing = self.canvas.get_snapshot(project_id)["nodes"]
            if existing:
                base_x = max(node.position_x + (node.width or 300) for node in existing) + 120.0

        created_nodes: list[CanvasNode] = []
        errors: list[dict[str, Any]] = []

        for index, spec in enumerate(node_specs):
            try:
                created_nodes.append(
                    self.canvas.create_node(
                        project_id,
                        {
                            "node_type": spec["node_type"],
                            "title": spec.get("title") or "",
                            "position_x": base_x + float(spec.get("position_x", 0)) + offset_x,
                            "position_y": float(spec.get("position_y", 0)) + offset_y,
                            "config": dict(spec.get("config") or {}),
                        },
                    )
                )
            except Exception as exc:  # noqa: BLE001  —— 单个节点失败不阻断整份模板
                errors.append({"kind": "node", "index": index, "error": str(exc)})

        created_edges = 0
        for spec in edge_specs:
            source_index = int(spec.get("source_index", -1))
            target_index = int(spec.get("target_index", -1))
            if not (0 <= source_index < len(node_specs) and 0 <= target_index < len(node_specs)):
                errors.append({"kind": "edge", "error": "模板连线索引越界", "edge": spec})
                continue
            if source_index >= len(created_nodes) or target_index >= len(created_nodes):
                errors.append({"kind": "edge", "error": "依赖节点创建失败", "edge": spec})
                continue
            try:
                self.canvas.create_edge(
                    project_id,
                    {
                        "source_node_id": created_nodes[source_index].id,
                        "source_handle": spec["source_handle"],
                        "target_node_id": created_nodes[target_index].id,
                        "target_handle": spec["target_handle"],
                    },
                )
                created_edges += 1
            except Exception as exc:  # noqa: BLE001
                errors.append({"kind": "edge", "error": str(exc), "edge": spec})

        return {
            "template_id": template.id,
            "template_name": template.name,
            "node_count": len(created_nodes),
            "edge_count": created_edges,
            "created_node_ids": [node.id for node in created_nodes],
            "errors": errors,
        }

    def instantiate_new_project(
        self,
        template_id: str,
        *,
        project_name: str = "",
        offset_x: float = 0.0,
        offset_y: float = 0.0,
    ) -> dict[str, Any]:
        """用模板新建一个项目并铺好节点。"""
        template = self.get_template(template_id)
        name = (project_name or template.name).strip() or template.name

        with unit_of_work(self.db):
            project = Project(
                name=name,
                description=template.description,
                viewport={"x": 0, "y": 0, "zoom": 1},
                settings={},
            )
            self.db.add(project)
            self.db.flush()
            project_id = project.id

        result = self.apply_to_canvas(
            project_id, template_id, offset_x=offset_x, offset_y=offset_y
        )
        return {
            "project_id": project_id,
            "project_name": name,
            "node_count": result["node_count"],
            "edge_count": result["edge_count"],
        }


__all__ = [
    "BUILTIN_NAMES",
    "BUILTIN_TEMPLATE_SPECS",
    "WorkflowTemplateService",
]
