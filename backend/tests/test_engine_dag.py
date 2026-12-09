"""DAG 领域引擎测试：端口契约、类型校验、环检测、拓扑排序、标脏传播。

这些测试完全不碰数据库与 HTTP，纯粹验证领域规则。
"""

from __future__ import annotations

import pytest
from app.engine import dag
from app.services.exceptions import ConflictError, NotFoundError, ValidationError


def connect(source: str, target: str, sh: str, th: str) -> dag.EdgeSpec:
    """构造一条显式端口的测试连线。"""
    return dag.EdgeSpec(source, sh, target, th)


# ================================================================ 端口契约


class TestPortContract:
    def test_five_core_node_types_plus_group(self) -> None:
        assert set(dag.NODE_TYPES) == {"text", "image", "video", "audio", "script", "group"}

    @pytest.mark.parametrize(
        ("node_type", "inputs", "outputs"),
        [
            ("text", {"text_in": "text"}, {"text_out": "text"}),
            ("image", {"prompt_in": "text", "ref_images": "image"}, {"image_out": "image"}),
            (
                "video",
                {
                    "prompt_in": "text",
                    "first_frame": "image",
                    "last_frame": "image",
                    "ref_images": "image",
                },
                {"video_out": "video"},
            ),
            ("audio", {"text_in": "text"}, {"audio_out": "audio"}),
            ("script", {"text_in": "text"}, {"shots_out": "script"}),
            ("group", {}, {}),
        ],
    )
    def test_ports_match_spec(self, node_type: str, inputs: dict, outputs: dict) -> None:
        ports = dag.ports_of(node_type)
        assert dict(ports.inputs) == inputs
        assert dict(ports.outputs) == outputs

    def test_unknown_node_type_rejected(self) -> None:
        with pytest.raises(ValidationError, match="未知节点类型"):
            dag.ports_of("hologram")

    def test_unknown_handle_rejected(self) -> None:
        with pytest.raises(ValidationError, match="没有输出端口"):
            dag.output_data_type("text", "video_out")
        with pytest.raises(ValidationError, match="没有输入端口"):
            dag.input_data_type("audio", "ref_images")

    def test_group_has_no_ports(self) -> None:
        assert dag.input_handles("group") == ()
        assert dag.output_handles("group") == ()


# ================================================================ 类型兼容


class TestTypeCompatibility:
    @pytest.mark.parametrize(
        ("source", "target", "expected"),
        [
            ("text", "text", True),
            ("script", "text", True),  # 分镜列表可作文本注入
            ("image", "text", False),
            ("image", "image", True),
            ("text", "image", False),
            ("video", "video", True),
            ("audio", "audio", True),
            ("audio", "image", False),
            ("script", "script", True),
            ("text", "script", False),
        ],
    )
    def test_compatibility_matrix(self, source: str, target: str, expected: bool) -> None:
        assert dag.is_type_compatible(source, target) is expected

    def test_unknown_target_type_rejected(self) -> None:
        with pytest.raises(ValidationError, match="未知端口数据类型"):
            dag.is_type_compatible("text", "hologram")


# ================================================================ 连线校验


class TestValidateConnection:
    def setup_method(self) -> None:
        self.types = {"t1": "text", "i1": "image", "v1": "video", "a1": "audio", "s1": "script"}

    def test_valid_text_to_text(self) -> None:
        self.types["t2"] = "text"
        spec = connect("t1", "t2", "text_out", "text_in")
        assert dag.validate_connection(self.types, spec, []) == "text"

    def test_rejects_self_loop(self) -> None:
        spec = connect("t1", "t1", "text_out", "text_in")
        with pytest.raises(ValidationError, match="不能连接到自身"):
            dag.validate_connection(self.types, spec, [])

    def test_rejects_missing_source(self) -> None:
        spec = connect("ghost", "i1", "text_out", "prompt_in")
        with pytest.raises(NotFoundError, match="源节点不存在"):
            dag.validate_connection(self.types, spec, [])

    def test_rejects_missing_target(self) -> None:
        spec = connect("t1", "ghost", "text_out", "text_in")
        with pytest.raises(NotFoundError, match="目标节点不存在"):
            dag.validate_connection(self.types, spec, [])

    def test_rejects_wrong_port_type(self) -> None:
        spec = connect("i1", "a1", "image_out", "text_in")
        with pytest.raises(ValidationError, match="端口类型不兼容"):
            dag.validate_connection(self.types, spec, [])

    def test_rejects_image_into_prompt(self) -> None:
        spec = connect("i1", "v1", "image_out", "prompt_in")
        with pytest.raises(ValidationError, match="端口类型不兼容"):
            dag.validate_connection(self.types, spec, [])

    def test_accepts_text_into_video_prompt(self) -> None:
        spec = connect("t1", "v1", "text_out", "prompt_in")
        assert dag.validate_connection(self.types, spec, []) == "text"

    def test_accepts_script_into_text_port(self) -> None:
        spec = connect("s1", "t1", "shots_out", "text_in")
        assert dag.validate_connection(self.types, spec, []) == "script"

    def test_accepts_image_into_first_frame(self) -> None:
        spec = connect("i1", "v1", "image_out", "first_frame")
        assert dag.validate_connection(self.types, spec, []) == "image"

    def test_rejects_duplicate_edge(self) -> None:
        spec = connect("t1", "t1b", "text_out", "text_in")
        self.types["t1b"] = "text"
        with pytest.raises(ConflictError, match="该连线已存在"):
            dag.validate_connection(self.types, spec, [spec])

    def test_single_input_handle_is_exclusive(self) -> None:
        self.types["t2"] = "text"
        existing = [connect("t2", "i1", "text_out", "prompt_in")]
        new = connect("t1", "i1", "text_out", "prompt_in")
        with pytest.raises(ConflictError, match="已有一条入边"):
            dag.validate_connection(self.types, new, existing)

    def test_ref_images_accepts_multiple(self) -> None:
        """ref_images 是唯一允许多条入边的端口。"""
        types = dict(self.types)
        types["i2"] = "image"
        types["i3"] = "image"
        existing = [dag.EdgeSpec("i2", "image_out", "i3", "ref_images")]
        spec = dag.EdgeSpec("i1", "image_out", "i3", "ref_images")
        assert dag.validate_connection(types, spec, existing) == "image"

    def test_group_container_cannot_connect(self) -> None:
        self.types["g1"] = "group"
        spec = connect("t1", "g1", "text_out", "text_in")
        with pytest.raises(ValidationError, match="不支持连线"):
            dag.validate_connection(self.types, spec, [])

    def test_rejects_cycle(self) -> None:
        # t1 -> t2 -> t3 已存在；新增 t3 -> t1 应被拒
        self.types.update({"t2": "text", "t3": "text"})
        existing = [
            connect("t1", "t2", "text_out", "text_in"),
            connect("t2", "t3", "text_out", "text_in"),
        ]
        closing = connect("t3", "t1", "text_out", "text_in")
        with pytest.raises(ConflictError, match="成环"):
            dag.validate_connection(self.types, closing, existing)

    def test_rejects_two_node_cycle(self) -> None:
        self.types["t2"] = "text"
        existing = [connect("t1", "t2", "text_out", "text_in")]
        back = connect("t2", "t1", "text_out", "text_in")
        with pytest.raises(ConflictError, match="成环"):
            dag.validate_connection(self.types, back, existing)


# ================================================================ 环检测


class TestCycleDetection:
    def test_no_cycle_in_chain(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("b", "out", "c", "in"),
        ]
        assert dag.would_create_cycle(edges, dag.EdgeSpec("c", "out", "d", "in")) is False

    def test_cycle_detected(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("b", "out", "c", "in"),
        ]
        assert dag.would_create_cycle(edges, dag.EdgeSpec("c", "out", "a", "in")) is True

    def test_direct_back_edge(self) -> None:
        edges = [dag.EdgeSpec("a", "out", "b", "in")]
        assert dag.would_create_cycle(edges, dag.EdgeSpec("b", "out", "a", "in")) is True

    def test_diamond_is_not_cycle(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("a", "out", "c", "in"),
            dag.EdgeSpec("b", "out", "d", "in"),
        ]
        assert dag.would_create_cycle(edges, dag.EdgeSpec("c", "out", "d", "in")) is False

    def test_assert_acyclic_raises_on_cycle(self) -> None:
        nodes = ["a", "b"]
        edges = [dag.EdgeSpec("a", "out", "b", "in"), dag.EdgeSpec("b", "out", "a", "in")]
        with pytest.raises(ConflictError, match="存在环"):
            dag.assert_acyclic(nodes, edges)


# ================================================================ 拓扑排序


class TestTopologicalSort:
    def test_linear_chain(self) -> None:
        nodes = ["a", "b", "c"]
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("b", "out", "c", "in"),
        ]
        assert dag.topological_sort(nodes, edges) == ["a", "b", "c"]

    def test_diamond_order_respects_dependencies(self) -> None:
        nodes = ["a", "b", "c", "d"]
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("a", "out", "c", "in"),
            dag.EdgeSpec("b", "out", "d", "in"),
            dag.EdgeSpec("c", "out", "d", "in"),
        ]
        order = dag.topological_sort(nodes, edges)
        assert order.index("a") < order.index("b")
        assert order.index("a") < order.index("c")
        assert order.index("b") < order.index("d")
        assert order.index("c") < order.index("d")
        assert set(order) == set(nodes)

    def test_isolated_nodes_included(self) -> None:
        order = dag.topological_sort(["a", "b", "solo"], [])
        assert set(order) == {"a", "b", "solo"}

    def test_duplicate_edges_do_not_break_indegree(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("a", "out", "b", "in"),
        ]
        assert dag.topological_sort(["a", "b"], edges) == ["a", "b"]

    def test_cycle_raises_with_cyclic_nodes(self) -> None:
        edges = [dag.EdgeSpec("a", "out", "b", "in"), dag.EdgeSpec("b", "out", "a", "in")]
        with pytest.raises(ConflictError) as excinfo:
            dag.topological_sort(["a", "b"], edges)
        assert set(excinfo.value.details["cyclic_nodes"]) == {"a", "b"}

    def test_edges_outside_scope_ignored(self) -> None:
        edges = [dag.EdgeSpec("x", "out", "a", "in")]
        assert dag.topological_sort(["a", "b"], edges) == ["a", "b"]


# ================================================================ 可达性 / 标脏


class TestReachability:
    def test_descendants_transitive(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("b", "out", "c", "in"),
            dag.EdgeSpec("c", "out", "d", "in"),
        ]
        assert dag.descendants("a", edges) == {"b", "c", "d"}
        assert dag.descendants("b", edges) == {"c", "d"}
        assert dag.descendants("d", edges) == set()

    def test_ancestors_transitive(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("b", "out", "c", "in"),
        ]
        assert dag.ancestors("c", edges) == {"a", "b"}

    def test_branching_descendants(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("a", "out", "c", "in"),
        ]
        assert dag.descendants("a", edges) == {"b", "c"}

    def test_stale_descendants_skips_running(self) -> None:
        edges = [
            dag.EdgeSpec("a", "out", "b", "in"),
            dag.EdgeSpec("a", "out", "c", "in"),
        ]
        statuses = {"b": "running", "c": "success"}
        assert dag.stale_descendants("a", edges, statuses) == ["c"]

    def test_stale_descendants_empty_when_leaf(self) -> None:
        assert dag.stale_descendants("leaf", [], {}) == []
