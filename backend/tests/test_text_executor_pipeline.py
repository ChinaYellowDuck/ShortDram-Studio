"""TextExecutor 新 action 测试（v1.1-2）。

覆盖 passthrough / novel_to_script / extract_characters / extract_assets，
以及缺少输入、取消等边界。
"""

from __future__ import annotations

import pytest
from app.engine.executors.text_executor import TextExecutor
from app.services.canvas_service import CanvasService
from app.services.exceptions import ValidationError
from app.services.project_service import ProjectService


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="文本流水线").id


@pytest.fixture
def canvas(db_session) -> CanvasService:  # noqa: ANN001
    return CanvasService(db_session)


NOVEL = "林夏推开天台的门。顾言站在栏杆边，风把他的风衣吹得猎猎作响。深夜天台。怀表在掌心发凉。"


class TestPassthrough:
    def test_outputs_original_text_without_llm(self, db_session, canvas, project_id) -> None:
        node = canvas.create_node(
            project_id,
            {"node_type": "text", "config": {"text": NOVEL, "action": "passthrough"}},
        )
        executor = TextExecutor(db_session)
        # 让 text_provider 在意外调用时直接爆炸，证明 passthrough 不调 LLM
        executor.registry.text_provider = lambda: (_ for _ in ()).throw(
            AssertionError("passthrough 不应调用 LLM")
        )

        output = executor.run(node)

        assert output["text"] == NOVEL
        assert output["action"] == "passthrough"
        assert output["model"] == "passthrough"
        assert node.status == "success"
        assert node.selected_take_id == output["take_id"]
        assert node.takes[0].content_text == NOVEL

    def test_empty_text_rejected(self, db_session, canvas, project_id) -> None:
        node = canvas.create_node(
            project_id, {"node_type": "text", "config": {"text": "", "action": "passthrough"}}
        )
        with pytest.raises(ValidationError, match="文本节点为空"):
            TextExecutor(db_session).run(node)


class TestNovelToScript:
    def test_calls_provider_and_stores_text(self, db_session, canvas, project_id) -> None:
        node = canvas.create_node(
            project_id,
            {
                "node_type": "text",
                "config": {
                    "text": NOVEL,
                    "action": "novel_to_script",
                    "style": "悬疑反转短剧",
                    "episode_count": 2,
                    "target_duration_sec": 60,
                },
            },
        )
        output = TextExecutor(db_session).run(node)

        assert "【剧名】" in output["text"]
        assert "== 第 2 集 ==" in output["text"]
        assert output["action"] == "novel_to_script"
        assert output["style"] == "悬疑反转短剧"
        assert node.status == "success"
        take = node.takes[0]
        assert take.meta["episode_count"] == 2
        assert take.meta["target_duration_sec"] == 60

    def test_uses_upstream_text(self, db_session, canvas, project_id) -> None:
        source = canvas.create_node(
            project_id,
            {"node_type": "text", "config": {"text": NOVEL, "action": "passthrough"}},
        )
        target = canvas.create_node(
            project_id,
            {"node_type": "text", "config": {"action": "novel_to_script"}},
        )
        canvas.create_edge(
            project_id,
            {
                "source_node_id": source.id,
                "source_handle": "text_out",
                "target_node_id": target.id,
                "target_handle": "text_in",
            },
        )
        output = TextExecutor(db_session).run(target)
        assert "【剧名】" in output["text"]


class TestExtractCharacters:
    def _node(self, canvas, project_id):
        return canvas.create_node(
            project_id,
            {
                "node_type": "text",
                "config": {"text": NOVEL, "action": "extract_characters", "style": "悬疑"},
            },
        )

    def test_writes_extracted_items_to_config_and_output(
        self, db_session, canvas, project_id
    ) -> None:
        node = self._node(canvas, project_id)
        output = TextExecutor(db_session).run(node)

        items = output["items"]
        assert isinstance(items, list) and len(items) >= 1
        assert all(item["asset_type"] == "character" for item in items)
        assert all(item["name"] and item["prompt"] for item in items)

        # config 同步落库，供 expand-prompts 使用
        refreshed = canvas.get_node(project_id, node.id)
        assert refreshed.config["extracted_kind"] == "character"
        assert len(refreshed.config["extracted_items"]) == len(items)
        assert output["kind"] == "character"
        assert output["action"] == "extract_characters"
        assert output["item_count"] == len(items)

    def test_summary_written_as_take(self, db_session, canvas, project_id) -> None:
        node = self._node(canvas, project_id)
        TextExecutor(db_session).run(node)
        take = node.takes[0]
        assert "共提炼" in take.content_text
        assert take.meta["item_count"] >= 1


class TestExtractAssets:
    def test_writes_scene_and_prop_items(self, db_session, canvas, project_id) -> None:
        node = canvas.create_node(
            project_id,
            {
                "node_type": "text",
                "config": {"text": NOVEL, "action": "extract_assets", "style": "悬疑"},
            },
        )
        output = TextExecutor(db_session).run(node)

        items = output["items"]
        assert isinstance(items, list) and len(items) >= 1
        types = {item["asset_type"] for item in items}
        assert types <= {"scene", "prop"}
        assert output["kind"] == "asset"
        assert output["action"] == "extract_assets"

        refreshed = canvas.get_node(project_id, node.id)
        assert refreshed.config["extracted_kind"] == "asset"
        assert refreshed.config["extracted_items"]


class TestCancelAndErrors:
    def test_cancelled_before_provider_returns_empty(self, db_session, canvas, project_id) -> None:
        node = canvas.create_node(
            project_id,
            {"node_type": "text", "config": {"text": NOVEL, "action": "novel_to_script"}},
        )
        output = TextExecutor(db_session).run(node, is_cancelled=lambda: True)
        assert output == {}

    def test_cancel_between_steps_returns_empty(self, db_session, canvas, project_id) -> None:
        node = canvas.create_node(
            project_id,
            {"node_type": "text", "config": {"text": NOVEL, "action": "extract_characters"}},
        )
        calls = {"n": 0}

        def is_cancelled() -> bool:
            calls["n"] += 1
            # 第一次（进入前）不取消，之后取消
            return calls["n"] > 1

        output = TextExecutor(db_session).run(node, is_cancelled=is_cancelled)
        assert output == {}

    def test_unknown_action_falls_back_to_expand(self, db_session, canvas, project_id) -> None:
        node = canvas.create_node(
            project_id,
            {"node_type": "text", "config": {"text": "写点什么", "action": "weird_mode"}},
        )
        output = TextExecutor(db_session).run(node)
        assert output["text"]
        assert output["action"] == "weird_mode"
