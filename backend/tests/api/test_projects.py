"""项目 CRUD API 测试。"""

from __future__ import annotations

from app.config import settings
from fastapi.testclient import TestClient

API = f"{settings.api_v1_prefix}/projects"


class TestProjectCreate:
    def test_create_minimal(self, client: TestClient) -> None:
        response = client.post(API, json={"name": "悬疑短剧"})
        assert response.status_code == 201
        body = response.json()
        assert body["name"] == "悬疑短剧"
        assert body["id"]
        assert body["viewport"]["zoom"] == 1.0
        assert body["created_at"]

    def test_create_with_description_and_viewport(self, client: TestClient) -> None:
        response = client.post(
            API,
            json={
                "name": "四镜头开场",
                "description": "一个反转开场",
                "viewport": {"x": 120.5, "y": -80, "zoom": 0.85},
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["description"] == "一个反转开场"
        assert body["viewport"] == {"x": 120.5, "y": -80.0, "zoom": 0.85}

    def test_blank_name_rejected(self, client: TestClient) -> None:
        response = client.post(API, json={"name": "   "})
        assert response.status_code == 422

    def test_missing_name_rejected(self, client: TestClient) -> None:
        assert client.post(API, json={}).status_code == 422

    def test_invalid_zoom_rejected(self, client: TestClient) -> None:
        response = client.post(API, json={"name": "x", "viewport": {"zoom": 0}})
        assert response.status_code == 422


class TestProjectRead:
    def test_list_empty(self, client: TestClient) -> None:
        response = client.get(API)
        assert response.status_code == 200
        body = response.json()
        assert body["items"] == []
        assert body["meta"]["total"] == 0

    def test_list_returns_created_projects(self, client: TestClient) -> None:
        for name in ("项目A", "项目B", "项目C"):
            client.post(API, json={"name": name})
        response = client.get(API)
        body = response.json()
        assert body["meta"]["total"] == 3
        assert len(body["items"]) == 3
        assert body["items"][0]["node_count"] == 0
        assert body["items"][0]["edge_count"] == 0

    def test_list_pagination(self, client: TestClient) -> None:
        for index in range(5):
            client.post(API, json={"name": f"项目{index}"})
        response = client.get(API, params={"limit": 2, "offset": 0})
        body = response.json()
        assert len(body["items"]) == 2
        assert body["meta"] == {"total": 5, "limit": 2, "offset": 0}

    def test_get_detail(self, client: TestClient) -> None:
        created = client.post(API, json={"name": "详情项目"}).json()
        response = client.get(f"{API}/{created['id']}")
        assert response.status_code == 200
        assert response.json()["id"] == created["id"]

    def test_get_missing_404(self, client: TestClient) -> None:
        response = client.get(f"{API}/00000000-0000-0000-0000-000000000000")
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"


class TestProjectUpdate:
    def test_rename(self, client: TestClient) -> None:
        created = client.post(API, json={"name": "旧名字"}).json()
        response = client.patch(f"{API}/{created['id']}", json={"name": "新名字"})
        assert response.status_code == 200
        assert response.json()["name"] == "新名字"

    def test_blank_rename_rejected(self, client: TestClient) -> None:
        created = client.post(API, json={"name": "名字"}).json()
        response = client.patch(f"{API}/{created['id']}", json={"name": "  "})
        assert response.status_code == 422

    def test_update_viewport(self, client: TestClient) -> None:
        created = client.post(API, json={"name": "视口项目"}).json()
        response = client.put(
            f"{API}/{created['id']}/viewport", json={"x": 30, "y": 40, "zoom": 1.75}
        )
        assert response.status_code == 200
        assert response.json()["viewport"] == {"x": 30.0, "y": 40.0, "zoom": 1.75}

    def test_update_description(self, client: TestClient) -> None:
        created = client.post(API, json={"name": "描述项目"}).json()
        response = client.patch(f"{API}/{created['id']}", json={"description": "更新后的描述"})
        assert response.json()["description"] == "更新后的描述"

    def test_update_missing_404(self, client: TestClient) -> None:
        response = client.patch(f"{API}/not-a-project", json={"name": "x"})
        assert response.status_code == 404


class TestProjectDelete:
    def test_delete(self, client: TestClient) -> None:
        created = client.post(API, json={"name": "待删除"}).json()
        response = client.delete(f"{API}/{created['id']}")
        assert response.status_code == 200
        assert client.get(f"{API}/{created['id']}").status_code == 404

    def test_delete_missing_404(self, client: TestClient) -> None:
        assert client.delete(f"{API}/nope").status_code == 404

    def test_delete_cascades_assets(self, client: TestClient) -> None:
        project = client.post(API, json={"name": "级联删除"}).json()
        asset = client.post(
            f"{settings.api_v1_prefix}/assets",
            json={"project_id": project["id"], "asset_type": "character", "name": "女主"},
        ).json()
        client.delete(f"{API}/{project['id']}")
        assert client.get(f"{settings.api_v1_prefix}/assets/{asset['id']}").status_code == 404
