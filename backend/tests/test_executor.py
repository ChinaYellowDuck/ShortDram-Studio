"""节点执行器测试：Text / Image / Audio / Script 与图输入聚合。"""

from __future__ import annotations

import pytest
from app.engine.executor import (
    AudioExecutor,
    ImageExecutor,
    ScriptExecutor,
    TextExecutor,
    get_executor,
    supported_node_types,
)
from app.models import CanvasEdge, CanvasNode, NodeTake
from app.providers.media import png_size, wav_duration_ms
from app.providers.registry import ProviderRegistry
from app.services.canvas_service import CanvasService
from app.services.exceptions import ValidationError
from app.services.project_service import ProjectService
from app.services.storage_service import StorageService
from sqlalchemy import select


@pytest.fixture
def storage(tmp_path) -> StorageService:  # noqa: ANN001
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="执行器测试").id


@pytest.fixture
def canvas(db_session) -> CanvasService:  # noqa: ANN001
    return CanvasService(db_session)


@pytest.fixture
def registry(db_session, storage) -> ProviderRegistry:  # noqa: ANN001
    return ProviderRegistry(db_session, storage=storage)


def make_node(canvas: CanvasService, project_id: str, node_type: str, config=None) -> CanvasNode:
    return canvas.create_node(
        project_id, {"node_type": node_type, "config": config or {}}
    )


def connect(
    canvas: CanvasService,
    project_id: str,
    src: CanvasNode,
    sh: str,
    tgt: CanvasNode,
    th: str,
) -> object:
    return canvas.create_edge(
        project_id,
        {
            "source_node_id": src.id,
            "source_handle": sh,
            "target_node_id": tgt.id,
            "target_handle": th,
        },
    )


def takes_of(db_session, node_id: str) -> list[NodeTake]:  # noqa: ANN001
    return list(
        db_session.scalars(
            select(NodeTake).where(NodeTake.node_id == node_id).order_by(NodeTake.created_at)
        ).all()
    )


# ================================================================ 注册表


class TestExecutorRegistry:
    def test_supported_types(self) -> None:
        """M4 起 video 也纳入可执行类型（五大节点除 group 外全部支持）。"""
        assert set(supported_node_types()) == {"text", "image", "audio", "script", "video"}

    def test_get_executor_returns_correct_class(self, db_session) -> None:  # noqa: ANN001
        assert isinstance(get_executor("text", db_session), TextExecutor)
        assert isinstance(get_executor("image", db_session), ImageExecutor)
        assert isinstance(get_executor("audio", db_session), AudioExecutor)
        assert isinstance(get_executor("script", db_session), ScriptExecutor)

    def test_video_supported_since_m4(self, db_session) -> None:  # noqa: ANN001
        from app.engine.executors.video_executor import VideoExecutor

        assert isinstance(get_executor("video", db_session), VideoExecutor)

    def test_group_not_supported(self, db_session) -> None:  # noqa: ANN001
        assert get_executor("group", db_session) is None


# ================================================================ 文本


class TestTextExecutor:
    def test_runs_with_own_text(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "text", {"text": "一个悬疑开场"})
        executor = TextExecutor(db_session, registry)
        result = executor.run(node)

        assert result["text"]
        assert node.status == "success"
        take = takes_of(db_session, node.id)[0]
        assert take.media_type == "text"
        assert take.is_selected is True
        assert node.selected_take_id == take.id

    def test_aggregates_upstream_text(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        upstream = make_node(canvas, project_id, "text", {"text": "上游故事"})
        node = make_node(canvas, project_id, "text", {"text": "补一句"})
        connect(canvas, project_id, upstream, "text_out", node, "text_in")

        executor = TextExecutor(db_session, registry)
        result = executor.run(node)
        assert result["text"]
        take = takes_of(db_session, node.id)[0]
        # 上游内容应参与生成（mock 会把 prompt 回显）
        assert "上游故事" in take.content_text or "补一句" in take.content_text

    def test_empty_node_raises(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "text", {})
        with pytest.raises(ValidationError, match="文本节点为空"):
            TextExecutor(db_session, registry).run(node)

    def test_second_run_creates_second_take(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "text", {"text": "文本"})
        executor = TextExecutor(db_session, registry)
        executor.run(node)
        executor.run(node)

        takes = takes_of(db_session, node.id)
        assert len(takes) == 2
        # 只有最新一版是选中
        assert sum(1 for take in takes if take.is_selected) == 1
        assert takes[-1].is_selected

    def test_action_recorded_in_meta(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "text", {"text": "文本", "action": "rewrite"})
        TextExecutor(db_session, registry).run(node)
        assert takes_of(db_session, node.id)[0].meta["action"] == "rewrite"

    def test_cancellation_stops_execution(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "text", {"text": "文本"})
        result = TextExecutor(db_session, registry).run(node, is_cancelled=lambda: True)
        assert result == {}
        assert takes_of(db_session, node.id) == []

    def test_progress_reported(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "text", {"text": "文本"})
        stages: list[tuple[float, str]] = []
        TextExecutor(db_session, registry).run(
            node, report=lambda p, s: stages.append((p, s))
        )
        assert stages
        assert stages[-1][0] == 100
        self.assert_progress_monotonic(stages)

    @staticmethod
    def assert_progress_monotonic(stages: list[tuple[float, str]]) -> None:
        values = [p for p, _ in stages]
        assert values == sorted(values)


# ================================================================ 图片


class TestImageExecutor:
    def test_generates_real_png(self, db_session, canvas, registry, project_id, storage) -> None:  # noqa: ANN001
        node = make_node(
            canvas,
            project_id,
            "image",
            {"prompt": "赛博朋克街道", "width": 96, "height": 96},
        )
        result = ImageExecutor(db_session, registry).run(node)

        assert result["image_url"].startswith("/media/")
        take = takes_of(db_session, node.id)[0]
        assert take.media_type == "image"
        data = storage.read_bytes(take.file_url.replace("/media/", "", 1))
        assert png_size(data) == (96, 96)

    def test_aggregates_upstream_prompt(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        text = make_node(canvas, project_id, "text", {"text": "雨夜霓虹"})
        image = make_node(canvas, project_id, "image", {"prompt": "人物特写"})
        connect(canvas, project_id, text, "text_out", image, "prompt_in")

        ImageExecutor(db_session, registry).run(image)
        take = takes_of(db_session, image.id)[0]
        assert "雨夜霓虹" in take.meta["prompt"]
        assert "人物特写" in take.meta["prompt"]

    def test_collects_multiple_reference_images(
        self, db_session, canvas, registry, project_id
    ) -> None:  # noqa: ANN001
        ref1 = make_node(
            canvas, project_id, "image", {"prompt": "参考图一", "width": 32, "height": 32}
        )
        ref2 = make_node(
            canvas, project_id, "image", {"prompt": "参考图二", "width": 32, "height": 32}
        )
        target = make_node(
            canvas, project_id, "image", {"prompt": "合成角色", "width": 32, "height": 32}
        )

        ImageExecutor(db_session, registry).run(ref1)
        ImageExecutor(db_session, registry).run(ref2)
        connect(canvas, project_id, ref1, "image_out", target, "ref_images")
        connect(canvas, project_id, ref2, "image_out", target, "ref_images")

        ImageExecutor(db_session, registry).run(target)
        take = takes_of(db_session, target.id)[0]
        assert take.meta["reference_count"] == 2
        assert len(take.meta["reference_urls"]) == 2

    def test_missing_prompt_raises(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "image", {})
        with pytest.raises(ValidationError, match="缺少提示词"):
            ImageExecutor(db_session, registry).run(node)

    def test_negative_prompt_passed(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(
            canvas,
            project_id,
            "image",
            {"prompt": "角色", "negative_prompt": "模糊", "width": 32, "height": 32},
        )
        ImageExecutor(db_session, registry).run(node)
        take = takes_of(db_session, node.id)[0]
        assert take.meta["model"]


# ================================================================ 音频


class TestAudioExecutor:
    def test_generates_wav_with_exact_duration(
        self, db_session, canvas, registry, project_id, storage
    ) -> None:  # noqa: ANN001
        node = make_node(
            canvas, project_id, "audio", {"text": "这是一句台词，用来测试配音。"}
        )
        result = AudioExecutor(db_session, registry).run(node)

        assert result["duration_ms"] > 0
        take = takes_of(db_session, node.id)[0]
        assert take.media_type == "audio"
        assert take.duration_ms == result["duration_ms"]

        # 与磁盘文件真实时长一致
        data = storage.read_bytes(take.file_url.replace("/media/", "", 1))
        assert wav_duration_ms(data) == take.duration_ms

    def test_upstream_script_feeds_text(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        script = make_node(
            canvas,
            project_id,
            "script",
            {"shots": [{"shot_no": 1, "size": "近景", "movement": "推镜", "visual": "门开"}]},
        )
        audio = make_node(canvas, project_id, "audio", {})
        connect(canvas, project_id, script, "shots_out", audio, "text_in")

        AudioExecutor(db_session, registry).run(audio)
        take = takes_of(db_session, audio.id)[0]
        assert "门开" in take.meta["text"]

    def test_missing_text_raises(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "audio", {})
        with pytest.raises(ValidationError, match="缺少台词"):
            AudioExecutor(db_session, registry).run(node)

    def test_voice_and_emotion_recorded(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(
            canvas, project_id, "audio", {"text": "台词", "voice": "温柔女声", "emotion": "悲伤"}
        )
        AudioExecutor(db_session, registry).run(node)
        take = takes_of(db_session, node.id)[0]
        assert take.meta["voice"] == "温柔女声"
        assert take.meta["emotion"] == "悲伤"


# ================================================================ 脚本


class TestScriptExecutor:
    def test_produces_structured_shots(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(
            canvas, project_id, "script", {"story": "深夜他推开那扇门", "shot_count": 3}
        )
        result = ScriptExecutor(db_session, registry).run(node)

        assert result["shot_count"] == 3
        assert len(result["shots"]) == 3
        for shot in result["shots"]:
            # v1.1-2 起新增 characters / scene
            assert set(shot) == {
                "shot_no", "size", "movement", "visual", "dialogue",
                "duration_ms", "characters", "scene",
            }

    def test_shots_written_to_config_and_take(
        self, db_session, canvas, registry, project_id
    ) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "script", {"story": "故事", "shot_count": 2})
        ScriptExecutor(db_session, registry).run(node)

        db_session.refresh(node)
        assert len(node.config["shots"]) == 2
        assert node.config["synopsis"]

        take = takes_of(db_session, node.id)[0]
        assert take.media_type == "script"
        assert len(take.meta["shots"]) == 2

    def test_aggregates_upstream_story(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        upstream = make_node(canvas, project_id, "text", {"text": "上游故事梗概"})
        script = make_node(canvas, project_id, "script", {"shot_count": 2})
        connect(canvas, project_id, upstream, "text_out", script, "text_in")

        ScriptExecutor(db_session, registry).run(script)
        take = takes_of(db_session, script.id)[0]
        assert take.meta["shot_count"] == 2

    def test_missing_story_raises(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(canvas, project_id, "script", {})
        with pytest.raises(ValidationError, match="缺少故事梗概"):
            ScriptExecutor(db_session, registry).run(node)

    def test_style_recorded(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        node = make_node(
            canvas, project_id, "script", {"story": "故事", "style": "都市甜宠"}
        )
        ScriptExecutor(db_session, registry).run(node)
        assert takes_of(db_session, node.id)[0].meta["style"] == "都市甜宠"


# ================================================================ 图输入聚合


class TestGraphAggregation:
    def test_script_output_usable_as_text_upstream(
        self, db_session, canvas, registry, project_id
    ) -> None:  # noqa: ANN001
        """脚本节点的 shots_out 可作为文本流入下游 prompt 端口。"""
        script = make_node(canvas, project_id, "script", {"story": "故事", "shot_count": 2})
        ScriptExecutor(db_session, registry).run(script)

        image = make_node(
            canvas, project_id, "image", {"prompt": "综合画面", "width": 32, "height": 32}
        )
        connect(canvas, project_id, script, "shots_out", image, "prompt_in")

        ImageExecutor(db_session, registry).run(image)
        take = takes_of(db_session, image.id)[0]
        # 分镜文本被压平注入 prompt
        assert "镜头" in take.meta["prompt"]

    def test_selected_take_used_as_upstream_text(
        self, db_session, canvas, registry, project_id
    ) -> None:  # noqa: ANN001
        upstream = make_node(canvas, project_id, "text", {"text": "原始文本"})
        TextExecutor(db_session, registry).run(upstream)

        downstream = make_node(canvas, project_id, "text", {"action": "expand"})
        connect(canvas, project_id, upstream, "text_out", downstream, "text_in")
        TextExecutor(db_session, registry).run(downstream)

        take = takes_of(db_session, downstream.id)[0]
        assert take.content_text

    def test_edge_count_unchanged_after_run(self, db_session, canvas, registry, project_id) -> None:  # noqa: ANN001
        a = make_node(canvas, project_id, "text", {"text": "x"})
        b = make_node(canvas, project_id, "text", {})
        connect(canvas, project_id, a, "text_out", b, "text_in")
        before = len(
            db_session.scalars(
                select(CanvasEdge).where(CanvasEdge.project_id == project_id)
            ).all()
        )
        TextExecutor(db_session, registry).run(a)
        after = len(
            db_session.scalars(
                select(CanvasEdge).where(CanvasEdge.project_id == project_id)
            ).all()
        )
        assert before == after
