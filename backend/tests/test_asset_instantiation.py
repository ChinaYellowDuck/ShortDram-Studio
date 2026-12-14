"""资产实例化服务测试（v1.1-1）：from-asset 创建、作用域校验、初始 Take。"""

from __future__ import annotations

import pytest
from app.models import CanvasNode, NodeTake
from app.services.asset_instantiation_service import (
    ASSET_NODE_TYPE_MAP,
    AssetInstantiationService,
    asset_node_type,
)
from app.services.asset_service import AssetService
from app.services.exceptions import NotFoundError, ValidationError
from app.services.project_service import ProjectService
from app.services.storage_service import StorageService


@pytest.fixture
def storage(tmp_path) -> StorageService:  # noqa: ANN001
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


@pytest.fixture
def project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="资产实例化").id


@pytest.fixture
def other_project_id(db_session) -> str:  # noqa: ANN001
    return ProjectService(db_session).create_project(name="其它项目").id


@pytest.fixture
def assets(db_session, storage) -> AssetService:  # noqa: ANN001
    return AssetService(db_session, storage)


@pytest.fixture
def instantiator(db_session) -> AssetInstantiationService:  # noqa: ANN001
    return AssetInstantiationService(db_session)


def make_asset(assets: AssetService, storage: StorageService, **kwargs) -> object:
    """创建一条带真实文件的资产（便于校验 Take.file_url）。"""
    _, url = storage.save_bytes(
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 32,
        "a.png",
        category="assets",
    )
    payload = {
        "asset_type": "character",
        "name": "女主角",
        "visual_anchor": "黑色短发，米色风衣",
        "file_url": url,
        **kwargs,
    }
    return assets.create_asset(payload)


# ================================================================ 类型映射


class TestAssetTypeMapping:
    def test_audio_maps_to_audio_node(self) -> None:
        assert asset_node_type("audio") == "audio"

    @pytest.mark.parametrize("asset_type", ["character", "scene", "prop"])
    def test_visual_assets_map_to_image_node(self, asset_type: str) -> None:
        assert asset_node_type(asset_type) == "image"

    def test_unknown_type_returns_none(self) -> None:
        assert asset_node_type("vehicle") is None

    def test_mapping_covers_all_asset_types(self) -> None:
        assert set(ASSET_NODE_TYPE_MAP) == {"audio", "character", "scene", "prop"}


# ================================================================ 创建节点


class TestCreateFromAsset:
    def test_creates_image_node_for_character(
        self, instantiator, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        result = instantiator.create_from_asset(project_id, asset.id)

        node = result.node
        assert node.node_type == "image"
        assert node.status == "success"
        assert node.title == "女主角"
        assert node.config["asset_id"] == asset.id
        assert node.config["asset_type"] == "character"
        assert node.config["visual_anchor"] == "黑色短发，米色风衣"
        # 提示词优先使用视觉锚点
        assert node.config["prompt"] == "黑色短发，米色风衣"

    def test_creates_audio_node_for_audio_asset(
        self, instantiator, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(
            assets, storage, project_id=project_id, asset_type="audio", name="配音"
        )
        result = instantiator.create_from_asset(project_id, asset.id)
        assert result.node.node_type == "audio"
        assert result.node.status == "success"

    def test_creates_initial_selected_take(
        self, instantiator, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        result = instantiator.create_from_asset(project_id, asset.id)

        take = result.take
        assert take is not None
        assert take.node_id == result.node.id
        assert take.media_type == "image"
        assert take.file_url == asset.file_url
        assert take.is_selected is True
        assert take.meta["source"] == "asset"
        assert take.meta["asset_id"] == asset.id
        assert result.node.selected_take_id == take.id

    def test_output_points_to_take(self, instantiator, assets, storage, project_id) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        result = instantiator.create_from_asset(project_id, asset.id)

        output = result.node.output
        assert output["image_url"] == asset.file_url
        assert output["take_id"] == result.take.id
        assert output["asset_id"] == asset.id

    def test_audio_output_uses_audio_url_key(
        self, instantiator, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(
            assets, storage, project_id=project_id, asset_type="audio", name="旁白"
        )
        result = instantiator.create_from_asset(project_id, asset.id)
        assert "audio_url" in result.node.output
        assert "image_url" not in result.node.output

    def test_position_and_custom_title(self, instantiator, assets, storage, project_id) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        result = instantiator.create_from_asset(
            project_id, asset.id, position_x=123.5, position_y=-45.0, title="自定义标题"
        )
        assert result.node.position_x == 123.5
        assert result.node.position_y == -45.0
        assert result.node.title == "自定义标题"

    def test_asset_without_file_generates_placeholder_image(
        self, instantiator, assets, project_id
    ) -> None:  # noqa: ANN001
        """纯文字图片资产也应开箱可见：自动生成占位图作为初始 Take。"""
        asset = assets.create_asset(
            {
                "project_id": project_id,
                "asset_type": "character",
                "name": "纯文字设定",
                "visual_anchor": "银发少年",
            }
        )
        result = instantiator.create_from_asset(project_id, asset.id)
        assert result.node.status == "success"
        assert result.take is not None, "应生成占位图 Take，让节点开箱可见"
        assert result.take.file_url is not None
        assert result.take.meta["generated_placeholder"] is True
        assert result.node.selected_take_id == result.take.id
        assert "image_url" in result.node.output

    def test_audio_asset_without_file_has_no_take(
        self, instantiator, assets, project_id
    ) -> None:  # noqa: ANN001
        """音频无文件时无法生成占位音，保持 pending 语义。"""
        asset = assets.create_asset(
            {
                "project_id": project_id,
                "asset_type": "audio",
                "name": "纯文字旁白",
                "visual_anchor": "低沉男声",
            }
        )
        result = instantiator.create_from_asset(project_id, asset.id)
        assert result.node.status == "success"
        assert result.take is None
        assert result.node.output["pending_generation"] is True

    def test_falls_back_to_description_when_no_anchor(
        self, instantiator, assets, project_id
    ) -> None:  # noqa: ANN001
        asset = assets.create_asset(
            {
                "project_id": project_id,
                "asset_type": "scene",
                "name": "场景",
                "description": "雨夜天台",
            }
        )
        result = instantiator.create_from_asset(project_id, asset.id)
        assert result.node.config["prompt"] == "雨夜天台"


# ================================================================ 校验


class TestScopeValidation:
    def test_cross_project_asset_rejected(
        self, instantiator, assets, storage, project_id, other_project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        with pytest.raises(ValidationError, match="属于其它项目"):
            instantiator.create_from_asset(other_project_id, asset.id)

    def test_global_asset_allowed(
        self, instantiator, assets, storage, other_project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=None)
        result = instantiator.create_from_asset(other_project_id, asset.id)
        assert result.node.project_id == other_project_id

    def test_missing_asset_404(self, instantiator, project_id) -> None:  # noqa: ANN001
        with pytest.raises(NotFoundError, match="资产不存在"):
            instantiator.create_from_asset(project_id, "ghost")

    def test_missing_project_404(self, instantiator, assets, storage, project_id) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        with pytest.raises(NotFoundError, match="项目不存在"):
            instantiator.create_from_asset("no-such-project", asset.id)


# ================================================================ 资产摘要


class TestAssetSummary:
    def test_lists_project_and_global_assets(
        self, instantiator, assets, storage, project_id, other_project_id
    ) -> None:  # noqa: ANN001
        make_asset(assets, storage, project_id=project_id, name="本项目角色")
        make_asset(assets, storage, project_id=None, name="全局场景", asset_type="scene")
        make_asset(assets, storage, project_id=other_project_id, name="别人项目")

        summary = instantiator.asset_summary(project_id)
        names = {item["name"] for item in summary}
        assert "本项目角色" in names
        assert "全局场景" in names
        assert "别人项目" not in names

    def test_scope_flag(self, instantiator, assets, storage, project_id) -> None:  # noqa: ANN001
        make_asset(assets, storage, project_id=None, name="全局")
        summary = instantiator.asset_summary(project_id)
        assert summary[0]["scope"] == "global"

    def test_summary_fields(self, instantiator, assets, storage, project_id) -> None:  # noqa: ANN001
        make_asset(assets, storage, project_id=project_id)
        item = instantiator.asset_summary(project_id)[0]
        assert set(item) == {
            "id",
            "asset_type",
            "name",
            "visual_anchor",
            "file_url",
            "scope",
        }

    def test_limit_respected(self, instantiator, assets, storage, project_id) -> None:  # noqa: ANN001
        for index in range(5):
            make_asset(assets, storage, project_id=project_id, name=f"资产{index}")
        assert len(instantiator.asset_summary(project_id, limit=3)) == 3


# ================================================================ 数据库持久化


class TestPersistence:
    def test_node_and_take_persisted(
        self, instantiator, assets, storage, project_id, db_session
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        result = instantiator.create_from_asset(project_id, asset.id)

        stored_node = db_session.get(CanvasNode, result.node.id)
        assert stored_node is not None
        assert stored_node.status == "success"

        stored_take = db_session.get(NodeTake, result.take.id)
        assert stored_take is not None
        assert stored_take.is_selected is True

    def test_multiple_instantiations_create_distinct_nodes(
        self, instantiator, assets, storage, project_id
    ) -> None:  # noqa: ANN001
        asset = make_asset(assets, storage, project_id=project_id)
        first = instantiator.create_from_asset(project_id, asset.id)
        second = instantiator.create_from_asset(project_id, asset.id, position_x=400)
        assert first.node.id != second.node.id
        assert first.take.id != second.take.id
