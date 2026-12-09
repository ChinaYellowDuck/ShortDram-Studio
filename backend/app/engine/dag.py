"""DAG 领域核心：端口类型校验、环检测、拓扑排序、标脏传播。

纯函数 + 轻量 dataclass，不依赖 FastAPI / SQLAlchemy，便于单测与跨层复用。

端口契约（与 `docs/v1-libtv-spec.md` §3 一一对应）::

    text   : text_in(text)                          -> text_out(text)
    image  : prompt_in(text), ref_images(image, 多)  -> image_out(image)
    video  : prompt_in(text), first_frame(image),
             last_frame(image), ref_images(image)    -> video_out(video)
    audio  : text_in(text)                           -> audio_out(audio)
    script : text_in(text)                           -> shots_out(script)
    group  : （容器节点，不参与连线）
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.services.exceptions import ConflictError, NotFoundError, ValidationError

# ---------------------------------------------------------------- 常量

NODE_TYPES: tuple[str, ...] = ("text", "image", "video", "audio", "script", "group")
DATA_TYPES: tuple[str, ...] = ("text", "image", "video", "audio", "script")

#: 容器节点不参与连线
CONTAINER_NODE_TYPE = "group"

#: 允许接多条入边的端口（其余输入端口只接受一条连线，避免语义歧义）
MULTI_INPUT_HANDLES: frozenset[str] = frozenset({"ref_images"})

#: 目标端口类型 -> 可接受的源数据类型
#: `script` 输出的是结构化分镜列表，本身可作文本注入 prompt 端口
ACCEPTED_SOURCE_TYPES: Mapping[str, frozenset[str]] = {
    "text": frozenset({"text", "script"}),
    "image": frozenset({"image"}),
    "video": frozenset({"video"}),
    "audio": frozenset({"audio"}),
    "script": frozenset({"script"}),
}


@dataclass(frozen=True, slots=True)
class NodePorts:
    """单个节点类型的端口声明。"""

    inputs: Mapping[str, str]
    outputs: Mapping[str, str]


NODE_PORTS: Mapping[str, NodePorts] = {
    "text": NodePorts(inputs={"text_in": "text"}, outputs={"text_out": "text"}),
    "image": NodePorts(
        inputs={"prompt_in": "text", "ref_images": "image"},
        outputs={"image_out": "image"},
    ),
    "video": NodePorts(
        inputs={
            "prompt_in": "text",
            "first_frame": "image",
            "last_frame": "image",
            "ref_images": "image",
        },
        outputs={"video_out": "video"},
    ),
    "audio": NodePorts(inputs={"text_in": "text"}, outputs={"audio_out": "audio"}),
    "script": NodePorts(inputs={"text_in": "text"}, outputs={"shots_out": "script"}),
    "group": NodePorts(inputs={}, outputs={}),
}


@dataclass(frozen=True, slots=True)
class EdgeSpec:
    """一条连线的领域视图（与 ORM 解耦）。"""

    source_node_id: str
    source_handle: str
    target_node_id: str
    target_handle: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.source_node_id, self.source_handle, self.target_node_id, self.target_handle)


# ---------------------------------------------------------------- 端口查询


def ports_of(node_type: str) -> NodePorts:
    """返回节点类型的端口声明，未知类型抛 ValidationError。"""
    ports = NODE_PORTS.get(node_type)
    if ports is None:
        raise ValidationError(
            f"未知节点类型：{node_type}", details={"allowed": list(NODE_TYPES)}
        )
    return ports


def input_handles(node_type: str) -> tuple[str, ...]:
    return tuple(ports_of(node_type).inputs)


def output_handles(node_type: str) -> tuple[str, ...]:
    return tuple(ports_of(node_type).outputs)


def output_data_type(node_type: str, handle: str) -> str:
    """输出端口的类型（校验 handle 合法）。"""
    ports = ports_of(node_type)
    data_type = ports.outputs.get(handle)
    if data_type is None:
        raise ValidationError(
            f"{node_type} 节点没有输出端口 {handle!r}",
            details={"allowed": list(ports.outputs)},
        )
    return data_type


def input_data_type(node_type: str, handle: str) -> str:
    """输入端口的期望类型（校验 handle 合法）。"""
    ports = ports_of(node_type)
    data_type = ports.inputs.get(handle)
    if data_type is None:
        raise ValidationError(
            f"{node_type} 节点没有输入端口 {handle!r}",
            details={"allowed": list(ports.inputs)},
        )
    return data_type


def is_type_compatible(source_data_type: str, target_data_type: str) -> bool:
    """源数据类型能否流入目标端口。"""
    accepted = ACCEPTED_SOURCE_TYPES.get(target_data_type)
    if accepted is None:
        raise ValidationError(f"未知端口数据类型：{target_data_type}")
    return source_data_type in accepted


# ---------------------------------------------------------------- 图结构


def build_adjacency(edges: Iterable[EdgeSpec]) -> dict[str, set[str]]:
    """构建出边邻接表（source -> {target...}）。"""
    adjacency: dict[str, set[str]] = {}
    for edge in edges:
        adjacency.setdefault(edge.source_node_id, set()).add(edge.target_node_id)
    return adjacency


def build_reverse_adjacency(edges: Iterable[EdgeSpec]) -> dict[str, set[str]]:
    """构建入边邻接表（target -> {source...}）。"""
    reverse: dict[str, set[str]] = {}
    for edge in edges:
        reverse.setdefault(edge.target_node_id, set()).add(edge.source_node_id)
    return reverse


def _reachable(start: str, adjacency: Mapping[str, set[str]]) -> set[str]:
    """从 start 出发可达的全部节点（不含 start 自身，除非构成环回到自己）。"""
    seen: set[str] = set()
    queue: deque[str] = deque([start])
    while queue:
        current = queue.popleft()
        for neighbour in adjacency.get(current, ()):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def descendants(node_id: str, edges: Iterable[EdgeSpec]) -> set[str]:
    """返回 node_id 的全部下游节点（传递闭包，不含自身）。"""
    return _reachable(node_id, build_adjacency(edges))


def ancestors(node_id: str, edges: Iterable[EdgeSpec]) -> set[str]:
    """返回 node_id 的全部上游节点（传递闭包，不含自身）。"""
    return _reachable(node_id, build_reverse_adjacency(edges))


def would_create_cycle(edges: Iterable[EdgeSpec], candidate: EdgeSpec) -> bool:
    """新增 candidate 后是否成环：即 candidate.target 是否已能到达 candidate.source。"""
    adjacency = build_adjacency(edges)
    return candidate.source_node_id in _reachable(candidate.target_node_id, adjacency)


def topological_sort(node_ids: Iterable[str], edges: Iterable[EdgeSpec]) -> list[str]:
    """Kahn 拓扑排序；存在环时抛 ConflictError。

    `node_ids` 会被限制为图中实际存在的节点，边中引用的外部节点自动忽略。
    """
    scope = set(node_ids)
    adjacency: dict[str, set[str]] = {node_id: set() for node_id in scope}
    indegree: dict[str, int] = dict.fromkeys(scope, 0)

    for edge in edges:
        if edge.source_node_id not in scope or edge.target_node_id not in scope:
            continue
        if edge.target_node_id in adjacency[edge.source_node_id]:
            continue  # 去重，避免重复边把入度加两次
        adjacency[edge.source_node_id].add(edge.target_node_id)
        indegree[edge.target_node_id] += 1

    # 保持稳定顺序，便于断言与前端可预测
    ordered_seed = [node_id for node_id in node_ids if node_id in scope]
    queue: deque[str] = deque(node for node in ordered_seed if indegree[node] == 0)
    result: list[str] = []
    while queue:
        current = queue.popleft()
        result.append(current)
        for neighbour in sorted(adjacency[current]):
            indegree[neighbour] -= 1
            if indegree[neighbour] == 0:
                queue.append(neighbour)

    if len(result) != len(scope):
        remaining = sorted(scope - set(result))
        raise ConflictError(
            "画布存在环，无法拓扑排序",
            details={"cyclic_nodes": remaining},
        )
    return result


def stale_descendants(
    node_id: str,
    edges: Iterable[EdgeSpec],
    statuses: Mapping[str, str],
) -> list[str]:
    """上游变化后需要标脏的下游节点（跳过正在运行的节点）。"""
    targets = descendants(node_id, edges)
    return sorted(target for target in targets if statuses.get(target) != "running")


# ---------------------------------------------------------------- 连线校验


def validate_connection(
    node_types: Mapping[str, str],
    edge: EdgeSpec,
    existing_edges: Sequence[EdgeSpec],
) -> str:
    """校验一条待新增的连线，返回其数据类型（即源输出端口类型）。

    校验顺序：节点存在 → 非容器/非自连 → 端口合法 → 类型兼容 →
    重复连线 → 单输入端口占用 → 环检测。
    """
    source_type = node_types.get(edge.source_node_id)
    if source_type is None:
        raise NotFoundError(f"连线源节点不存在：{edge.source_node_id}")
    target_type = node_types.get(edge.target_node_id)
    if target_type is None:
        raise NotFoundError(f"连线目标节点不存在：{edge.target_node_id}")

    if source_type == CONTAINER_NODE_TYPE or target_type == CONTAINER_NODE_TYPE:
        raise ValidationError("分组容器节点不支持连线")
    if edge.source_node_id == edge.target_node_id:
        raise ValidationError("节点不能连接到自身")

    data_type = output_data_type(source_type, edge.source_handle)
    expected_type = input_data_type(target_type, edge.target_handle)
    if not is_type_compatible(data_type, expected_type):
        raise ValidationError(
            f"端口类型不兼容：{source_type}.{edge.source_handle}({data_type}) "
            f"无法连接到 {target_type}.{edge.target_handle}({expected_type})",
            details={
                "source_data_type": data_type,
                "target_port_type": expected_type,
            },
        )

    for existing in existing_edges:
        if existing.key == edge.key:
            raise ConflictError("该连线已存在", details={"edge": list(edge.key)})

    if edge.target_handle not in MULTI_INPUT_HANDLES:
        for existing in existing_edges:
            if (
                existing.target_node_id == edge.target_node_id
                and existing.target_handle == edge.target_handle
            ):
                raise ConflictError(
                    f"端口 {edge.target_handle} 已有一条入边，请先删除后再连接",
                    details={"handle": edge.target_handle},
                )

    if would_create_cycle(existing_edges, edge):
        raise ConflictError(
            "该连线会使工作流成环",
            details={
                "source_node_id": edge.source_node_id,
                "target_node_id": edge.target_node_id,
            },
        )

    return data_type


def assert_acyclic(node_ids: Iterable[str], edges: Iterable[EdgeSpec]) -> None:
    """整图环检测（成环抛 ConflictError）。"""
    topological_sort(node_ids, edges)


__all__ = [
    "ACCEPTED_SOURCE_TYPES",
    "CONTAINER_NODE_TYPE",
    "DATA_TYPES",
    "EdgeSpec",
    "MULTI_INPUT_HANDLES",
    "NODE_PORTS",
    "NODE_TYPES",
    "NodePorts",
    "ancestors",
    "assert_acyclic",
    "build_adjacency",
    "build_reverse_adjacency",
    "descendants",
    "input_data_type",
    "input_handles",
    "is_type_compatible",
    "output_data_type",
    "output_handles",
    "ports_of",
    "stale_descendants",
    "topological_sort",
    "validate_connection",
    "would_create_cycle",
]
