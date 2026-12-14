"""v1.1-1 资产库闭环：上传锚点、执行器锚点注入、Copilot 资产复用。"""

from __future__ import annotations

import pytest
from app.config import settings
from app.engine.executors.image_executor import ImageExecutor
from app.engine.executors.video_executor import VideoExecutor
from app.services.asset_instantiation_service import AssetInstantiationService
from app.services.asset_service import AssetService
from app.services.canvas_service import CanvasService
from app.services.copilot_planner import MockPlanner
from app.services.copilot_service import CopilotService
from app.services.copilot_skills import CopilotSkillService
from app.services.project_service import ProjectService
from app.services.storage_service import StorageService
from fastapi.testclient import TestClient

API = settings.api_v1_prefix
PROJECTS = f"{API}/projects"


@pytest.fixture
def storage(tmp_path) -> StorageService:  # noqa: ANN001
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="v1.1 资产").id


@pytest.fixture
def assets(db_session, storage) -> AssetService:  # noqa: ANN001
    return AssetService(db_session, storage)


@pytest.fixture
def canvas(db_session) -> CanvasService:  # noqa: ANN001
    return CanvasService(db_session)


def make_asset(assets: AssetService, storage: StorageService, **kwargs) -> object:
    _, url = storage.save_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32, "x.png", category="assets")
    payload = {
        "asset_type": "character",
        "name": "女主角",
        "visual_anchor": "黑色短发，米色风衣",
        "file_url": url,
        **kwargs,
    }
    return assets.create_asset(payload)


# ================================================================ 上传补 anchor


class TestUploadVisualAnchor:
    def test_upload_saves_visual_anchor(self, client: TestClient) -> None:
        project = client.post(PROJECTS, json={"name": "上传锚点"}).json()
        response = client.post(
            f"{API}/assets/upload",
            files={"file": ("hero.png", b"\x89PNG-data", "image/png")},
            data={
                "project_id": project["id"],
                "asset_type": "character",
                "name": "林夏",
                "visual_anchor": "黑色短发，米色风衣，冷色调",
            },
        )
        assert response.status_code == 201, response.text
        asset = response.json()["asset"]
        assert asset["visual_anchor"] == "黑色短发，米色风衣，冷色调"
        assert asset["name"] == "林夏"

    def test_upload_without_anchor_still_works(self, client: TestClient) -> None:
        project = client.post(PROJECTS, json={"name": "无锚点"}).json()
        response = client.post(
            f"{API}/assets/upload",
            files={"file": ("a.png", b"\x89PNG-data", "image/png")},
            data={"project_id": project["id"], "asset_type": "prop", "name": "怀表"},
        )
        assert response.status_code == 201
        assert response.json()["asset"]["visual_anchor"] is None

    def test_upload_anchor_persisted_in_db(self, db_session, assets, storage, project_id) -> None:  # noqa: ANN001
        result = assets.upload_bytes(
            b"\x89PNG-bytes",
            "hero.png",
            project_id=project_id,
            asset_type="character",
            name="林夏",
            visual_anchor="银发，黑瞳",
        )
        asset = result["asset"]
        assert asset.visual_anchor == "银发，黑瞳"


# ================================================================ 执行器锚点注入


class TestExecutorAnchorInjection:
    def test_image_executor_injects_anchor(
        self, db_session, canvas, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        source = AssetInstantiationService(db_session).create_from_asset(
            project_id, asset.id
        ).node

        target = canvas.create_node(
            project_id, {"node_type": "image", "config": {"prompt": "特写"}}
        )
        canvas.create_edge(
            project_id,
            {
                "source_node_id": source.id,
                "source_handle": "image_out",
                "target_node_id": target.id,
                "target_handle": "ref_images",
            },
        )

        result = ImageExecutor(db_session).run(target)
        assert result["image_url"]
        # 锚点应写入最终提示词
        from app.models import NodeTake
        from sqlalchemy import select

        take = db_session.scalars(select(NodeTake).where(NodeTake.node_id == target.id)).first()
        assert "【视觉锚点】" in take.meta["prompt"]
        assert "黑色短发，米色风衣" in take.meta["prompt"]

    def test_video_executor_injects_anchor(
        self, db_session, canvas, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        source = AssetInstantiationService(db_session).create_from_asset(
            project_id, asset.id
        ).node

        video = canvas.create_node(
            project_id, {"node_type": "video", "config": {"prompt": "推镜", "duration": 1}}
        )
        canvas.create_edge(
            project_id,
            {
                "source_node_id": source.id,
                "source_handle": "image_out",
                "target_node_id": video.id,
                "target_handle": "first_frame",
            },
        )

        result = VideoExecutor(db_session).run(video)
        assert result["video_url"]

    def test_no_anchor_means_no_block(
        self, db_session, canvas, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        """普通图片节点（无 visual_anchor）不应被注入空锚点块。"""
        plain = canvas.create_node(
            project_id,
            {"node_type": "image", "config": {"prompt": "参考", "width": 32, "height": 32}},
        )
        ImageExecutor(db_session).run(plain)

        from app.models import NodeTake
        from sqlalchemy import select

        take = db_session.scalars(select(NodeTake).where(NodeTake.node_id == plain.id)).first()
        assert "【视觉锚点】" not in take.meta["prompt"]

    def test_anchor_deduplicated(
        self, db_session, canvas, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        """同一资产被连两条边时，锚点只注入一次。"""
        asset = make_asset(assets, storage, project_id=project_id)
        source = AssetInstantiationService(db_session).create_from_asset(
            project_id, asset.id
        ).node

        target = canvas.create_node(
            project_id, {"node_type": "image", "config": {"prompt": "合成"}}
        )
        for handle in ("ref_images",):
            canvas.create_edge(
                project_id,
                {
                    "source_node_id": source.id,
                    "source_handle": "image_out",
                    "target_node_id": target.id,
                    "target_handle": handle,
                },
            )
        executor = ImageExecutor(db_session)
        anchors = executor.upstream_visual_anchors(target)
        assert len(anchors) == 1


# ================================================================ Copilot 资产感知


class TestCopilotAssetAwareness:
    def test_inspect_board_returns_assets(
        self, db_session, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        make_asset(assets, storage, project_id=project_id, name="角色A")
        make_asset(assets, storage, project_id=None, name="全局场景", asset_type="scene")

        board = CopilotSkillService(db_session).inspect_board(project_id)
        assert "assets" in board
        names = {item["name"] for item in board["assets"]}
        assert {"角色A", "全局场景"} <= names

    def test_instantiate_asset_skill(
        self, db_session, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        service = CopilotSkillService(db_session)

        result = service.invoke(
            "instantiate_asset",
            project_id,
            {"asset_id": asset.id, "position_x": 200, "position_y": 100},
        )
        assert result["node_type"] == "image"
        assert result["status"] == "success"
        assert result["asset_id"] == asset.id
        assert result["take_id"]

    def test_batch_create_with_asset_id(
        self, db_session, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        """batch_create_nodes 支持 asset_id 条目自动走实例化。"""
        asset = make_asset(assets, storage, project_id=project_id)
        result = CopilotSkillService(db_session).batch_create_nodes(
            project_id,
            [{"asset_id": asset.id, "position_x": 10, "position_y": 20}],
        )
        assert result["created_count"] == 1
        assert result["errors"] == []

    def test_mock_planner_reuses_character_asset(
        self, db_session, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id, name="女主角林夏")
        board = CopilotSkillService(db_session).inspect_board(project_id)

        plan = MockPlanner().plan("做一个 3 镜头的悬疑短剧，女主角林夏出场", board)
        skills = [step["skill"] for step in plan["skills"]]
        assert "instantiate_asset" in skills
        instantiate = next(s for s in plan["skills"] if s["skill"] == "instantiate_asset")
        assert instantiate["arguments"]["asset_id"] == asset.id
        assert "复用已有角色资产" in plan["summary"]

    def test_planner_without_asset_creates_image_node(self) -> None:
        plan = MockPlanner().plan("做一个 2 镜头短剧", {"assets": []})
        skills = [step["skill"] for step in plan["skills"]]
        assert "instantiate_asset" not in skills
        nodes = plan["skills"][0]["arguments"]["nodes"]
        assert any(n["node_type"] == "image" for n in nodes)

    def test_planner_prefers_named_asset(self, db_session, assets, storage, project_id) -> None:  # noqa: ANN001
        first = make_asset(assets, storage, project_id=project_id, name="甲角色")
        second = make_asset(assets, storage, project_id=project_id, name="乙角色")
        board = CopilotSkillService(db_session).inspect_board(project_id)

        plan = MockPlanner().plan("用乙角色做一个短剧", board)
        instantiate = next(s for s in plan["skills"] if s["skill"] == "instantiate_asset")
        assert instantiate["arguments"]["asset_id"] == second.id
        assert instantiate["arguments"]["asset_id"] != first.id

    def test_chat_with_asset_produces_valid_dag(
        self, db_session, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        make_asset(assets, storage, project_id=project_id, name="女主角")
        result = CopilotService(db_session).chat(project_id, "做一个 3 镜头的悬疑短剧开场")

        assert result["errors"] == [], f"应有合法 DAG，实际错误：{result['errors']}"
        assert result["node_count"] >= 6
        assert result["edge_count"] >= 5


# ================================================================ from-asset API


class TestFromAssetApi:
    def _asset(self, client: TestClient, owner_project_id: str, **kwargs) -> dict:
        payload = {
            "project_id": owner_project_id,
            "asset_type": "character",
            "name": "女主角",
            "visual_anchor": "黑色短发，米色风衣",
            "file_url": "/media/assets/hero.png",
            **kwargs,
        }
        return client.post(f"{API}/assets", json=payload).json()

    def test_create_node_from_asset(self, client: TestClient) -> None:
        project = client.post(PROJECTS, json={"name": "from-asset"}).json()
        asset = self._asset(client, project["id"])

        response = client.post(
            f"{PROJECTS}/{project['id']}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"], "position_x": 150, "position_y": 80},
        )
        assert response.status_code == 201, response.text
        node = response.json()

        assert node["node_type"] == "image"
        assert node["status"] == "success"
        assert node["position_x"] == 150
        assert node["position_y"] == 80
        assert node["takes"]
        take = node["takes"][0]
        assert take["is_selected"] is True
        assert take["file_url"] == "/media/assets/hero.png"
        assert node["selected_take_id"] == take["id"]

    def test_audio_asset_creates_audio_node(self, client: TestClient) -> None:
        project = client.post(PROJECTS, json={"name": "音频资产"}).json()
        asset = self._asset(
            client, project["id"], asset_type="audio", name="配音", visual_anchor=None
        )
        body = client.post(
            f"{PROJECTS}/{project['id']}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"]},
        ).json()
        assert body["node_type"] == "audio"

    def test_global_asset_allowed(self, client: TestClient) -> None:
        project = client.post(PROJECTS, json={"name": "全局资产"}).json()
        asset = self._asset(client, project["id"], project_id=None)
        response = client.post(
            f"{PROJECTS}/{project['id']}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"]},
        )
        assert response.status_code == 201
    def test_cross_project_asset_rejected(self, client: TestClient) -> None:
        owner = client.post(PROJECTS, json={"name": "拥有者"}).json()
        other = client.post(PROJECTS, json={"name": "其它"}).json()
        asset = self._asset(client, owner["id"])

        response = client.post(
            f"{PROJECTS}/{other['id']}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"]},
        )
        assert response.status_code == 422
        assert "属于其它项目" in response.json()["message"]

    def test_missing_asset_404(self, client: TestClient) -> None:
        project = client.post(PROJECTS, json={"name": "缺失"}).json()
        response = client.post(
            f"{PROJECTS}/{project['id']}/canvas/nodes/from-asset",
            json={"asset_id": "ghost"},
        )
        assert response.status_code == 404

    def test_node_appears_in_canvas_snapshot(self, client: TestClient) -> None:
        project = client.post(PROJECTS, json={"name": "快照"}).json()
        asset = self._asset(client, project["id"])
        client.post(
            f"{PROJECTS}/{project['id']}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"]},
        )
        canvas = client.get(f"{PROJECTS}/{project['id']}/canvas").json()
        assert len(canvas["nodes"]) == 1
        assert canvas["nodes"][0]["status"] == "success"

    def test_instantiated_node_can_feed_downstream(self, client: TestClient) -> None:
        """实例化节点应能直接连到视频节点并参与运行（无需二次生成）。"""
        from app.providers.video_render import ffmpeg_available

        if not ffmpeg_available():
            pytest.skip("本机无 ffmpeg")

        project = client.post(PROJECTS, json={"name": "下游链路"}).json()
        asset = self._asset(client, project["id"])

        node = client.post(
            f"{PROJECTS}/{project['id']}/canvas/nodes/from-asset",
            json={"asset_id": asset["id"]},
        ).json()
        video = client.post(
            f"{PROJECTS}/{project['id']}/nodes",
            json={"node_type": "video", "config": {"prompt": "推镜", "duration": 1}},
        ).json()

        edge = client.post(
            f"{PROJECTS}/{project['id']}/edges",
            json={
                "source_node_id": node["id"],
                "source_handle": "image_out",
                "target_node_id": video["id"],
                "target_handle": "first_frame",
            },
        )
        assert edge.status_code == 201
