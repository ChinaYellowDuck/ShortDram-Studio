"""资产库 API 测试（含上传接口与路径穿越防护）。"""

from __future__ import annotations

import io

from app.config import settings
from fastapi.testclient import TestClient

PROVIDERS_API = f"{settings.api_v1_prefix}/providers"
PROJECTS_API = f"{settings.api_v1_prefix}/projects"
API = f"{settings.api_v1_prefix}/assets"


def _create_project(client: TestClient, name: str = "资产项目") -> str:
    return client.post(PROJECTS_API, json={"name": name}).json()["id"]


class TestAssetCreate:
    def test_create_global_asset(self, client: TestClient) -> None:
        response = client.post(
            API,
            json={
                "asset_type": "character",
                "name": "女主·林夏",
                "description": "25 岁，短发，冷静",
                "visual_anchor": "黑色短发，米色风衣，冷色调",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["project_id"] is None
        assert body["asset_type"] == "character"
        assert body["visual_anchor"].startswith("黑色短发")

    def test_create_project_asset(self, client: TestClient) -> None:
        project_id = _create_project(client)
        response = client.post(
            API,
            json={
                "project_id": project_id,
                "asset_type": "scene",
                "name": "深夜天台",
            },
        )
        assert response.status_code == 201
        assert response.json()["project_id"] == project_id

    def test_create_with_unknown_project_404(self, client: TestClient) -> None:
        response = client.post(
            API,
            json={"project_id": "ghost", "asset_type": "scene", "name": "x"},
        )
        assert response.status_code == 404

    def test_invalid_asset_type_rejected(self, client: TestClient) -> None:
        response = client.post(API, json={"asset_type": "vehicle", "name": "x"})
        assert response.status_code == 422

    def test_blank_name_rejected(self, client: TestClient) -> None:
        response = client.post(API, json={"asset_type": "prop", "name": "   "})
        assert response.status_code == 422

    def test_all_four_asset_types_supported(self, client: TestClient) -> None:
        for asset_type in ("character", "scene", "prop", "audio"):
            response = client.post(API, json={"asset_type": asset_type, "name": asset_type})
            assert response.status_code == 201


class TestAssetRead:
    def test_list_includes_global_and_project(self, client: TestClient) -> None:
        project_id = _create_project(client)
        client.post(API, json={"asset_type": "character", "name": "全局角色"})
        client.post(
            API, json={"project_id": project_id, "asset_type": "scene", "name": "项目场景"}
        )
        items = client.get(API, params={"project_id": project_id}).json()["items"]
        names = {item["name"] for item in items}
        assert names == {"全局角色", "项目场景"}

    def test_list_can_exclude_global(self, client: TestClient) -> None:
        project_id = _create_project(client)
        client.post(API, json={"asset_type": "character", "name": "全局角色"})
        client.post(
            API, json={"project_id": project_id, "asset_type": "scene", "name": "项目场景"}
        )
        items = client.get(
            API, params={"project_id": project_id, "include_global": False}
        ).json()["items"]
        assert [item["name"] for item in items] == ["项目场景"]

    def test_filter_by_type(self, client: TestClient) -> None:
        client.post(API, json={"asset_type": "character", "name": "人"})
        client.post(API, json={"asset_type": "audio", "name": "音"})
        items = client.get(API, params={"asset_type": "audio"}).json()["items"]
        assert [item["name"] for item in items] == ["音"]

    def test_keyword_search(self, client: TestClient) -> None:
        client.post(API, json={"asset_type": "character", "name": "林夏", "description": "冷静"})
        client.post(API, json={"asset_type": "character", "name": "顾言", "description": "冷酷"})
        items = client.get(API, params={"keyword": "冷"}).json()["items"]
        assert len(items) == 2

    def test_get_detail_and_missing(self, client: TestClient) -> None:
        created = client.post(API, json={"asset_type": "prop", "name": "怀表"}).json()
        assert client.get(f"{API}/{created['id']}").json()["name"] == "怀表"
        assert client.get(f"{API}/nope").status_code == 404


class TestAssetUpdateDelete:
    def test_update_fields(self, client: TestClient) -> None:
        created = client.post(API, json={"asset_type": "prop", "name": "旧名"}).json()
        response = client.patch(
            f"{API}/{created['id']}",
            json={"name": "新名", "visual_anchor": "银色怀表，表盘有裂纹"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["name"] == "新名"
        assert "裂纹" in body["visual_anchor"]

    def test_update_invalid_type(self, client: TestClient) -> None:
        created = client.post(API, json={"asset_type": "prop", "name": "x"}).json()
        response = client.patch(f"{API}/{created['id']}", json={"asset_type": "bad"})
        assert response.status_code == 422

    def test_delete_asset(self, client: TestClient) -> None:
        created = client.post(API, json={"asset_type": "prop", "name": "待删"}).json()
        assert client.delete(f"{API}/{created['id']}").status_code == 200
        assert client.get(f"{API}/{created['id']}").status_code == 404

    def test_delete_missing_404(self, client: TestClient) -> None:
        assert client.delete(f"{API}/nope").status_code == 404


class TestAssetUpload:
    def test_upload_file_only(self, client: TestClient) -> None:
        files = {"file": ("角色参考.png", b"fake-png-bytes", "image/png")}
        response = client.post(f"{API}/upload", files=files)
        assert response.status_code == 201
        body = response.json()
        assert body["file_url"].startswith(f"{settings.media_url_prefix}/")
        assert body["size"] == len(b"fake-png-bytes")
        assert body["filename"].endswith(".png")
        assert body["asset"] is None

    def test_upload_creates_asset_when_type_given(self, client: TestClient) -> None:
        project_id = _create_project(client, "上传项目")
        files = {"file": ("scene.jpg", b"jpg-bytes", "image/jpeg")}
        data = {
            "project_id": project_id,
            "asset_type": "scene",
            "name": "黄昏街道",
        }
        response = client.post(f"{API}/upload", files=files, data=data)
        assert response.status_code == 201
        body = response.json()
        assert body["asset"] is not None
        assert body["asset"]["name"] == "黄昏街道"
        assert body["asset"]["project_id"] == project_id
        assert body["asset"]["file_url"] == body["file_url"]

    def test_uploaded_file_is_served_over_media(self, client: TestClient) -> None:
        payload = b"served-content-123"
        files = {"file": ("serve.wav", payload, "audio/wav")}
        body = client.post(f"{API}/upload", files=files).json()
        served = client.get(body["file_url"])
        assert served.status_code == 200
        assert served.content == payload

    def test_upload_with_bad_asset_type_rejected(self, client: TestClient) -> None:
        files = {"file": ("x.png", b"data", "image/png")}
        response = client.post(f"{API}/upload", files=files, data={"asset_type": "bad"})
        assert response.status_code == 422

    def test_upload_with_unknown_project_404(self, client: TestClient) -> None:
        files = {"file": ("x.png", b"data", "image/png")}
        response = client.post(f"{API}/upload", files=files, data={"project_id": "ghost"})
        assert response.status_code == 404

    def test_upload_traversal_filename_is_sanitized(self, client: TestClient) -> None:
        files = {"file": ("../../../evil.png", b"evil", "image/png")}
        body = client.post(f"{API}/upload", files=files).json()
        assert ".." not in body["file_url"]
        assert body["filename"].endswith("evil.png")

    def test_upload_empty_file_rejected(self, client: TestClient) -> None:
        files = {"file": ("empty.png", io.BytesIO(b"").read(), "image/png")}
        response = client.post(f"{API}/upload", files=files)
        assert response.status_code == 422

    def test_upload_requires_file_field(self, client: TestClient) -> None:
        assert client.post(f"{API}/upload").status_code == 422


class TestAssetDeleteWithFile:
    def test_delete_asset_with_file(self, client: TestClient) -> None:
        files = {"file": ("cleanup.png", b"bytes-to-delete", "image/png")}
        upload = client.post(
            f"{API}/upload", files=files, data={"asset_type": "character", "name": "清理"}
        ).json()
        asset_id = upload["asset"]["id"]
        file_url = upload["file_url"]

        assert client.delete(f"{API}/{asset_id}", params={"delete_file": True}).status_code == 200
        assert client.get(file_url).status_code == 404
