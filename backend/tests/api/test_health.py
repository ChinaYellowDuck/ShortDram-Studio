"""API 基础测试：健康检查、/media 静态挂载、未知路由响应。"""

from __future__ import annotations

from app.config import settings
from fastapi.testclient import TestClient

API = settings.api_v1_prefix


class TestHealthCheck:
    def test_health_ok(self, client: TestClient) -> None:
        response = client.get(f"{API}/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["database"] == "ok"
        assert body["app_name"] == settings.app_name
        assert body["app_version"] == settings.app_version

    def test_health_reports_environment(self, client: TestClient) -> None:
        body = client.get(f"{API}/health").json()
        assert body["environment"] == settings.app_env

    def test_docs_available(self, client: TestClient) -> None:
        assert client.get("/api/docs").status_code == 200

    def test_openapi_document_served(self, client: TestClient) -> None:
        response = client.get("/api/openapi.json")
        assert response.status_code == 200
        assert "/api/v1/health" in response.json()["paths"]


class TestUnknownRoute:
    def test_unknown_route_returns_json(self, client: TestClient) -> None:
        response = client.get(f"{API}/no-such-endpoint")
        assert response.status_code == 404
        assert response.json()["code"] == "http_error"


class TestMediaMount:
    def test_media_prefix_serves_uploaded_file(self, client: TestClient) -> None:
        from app.services.storage_service import get_storage_service

        storage = get_storage_service()
        relative, url = storage.save_bytes(b"media-body", "probe.txt", category="smoke")
        response = client.get(url)
        assert response.status_code == 200
        assert response.content == b"media-body"
        storage.delete(relative)

    def test_media_missing_file_404(self, client: TestClient) -> None:
        response = client.get(f"{settings.media_url_prefix}/no-such-file.png")
        assert response.status_code == 404
