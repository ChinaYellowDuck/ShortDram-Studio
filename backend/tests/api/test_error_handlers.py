"""DomainError → HTTP 的全局异常处理契约测试（基于 resources 路由）。"""

from __future__ import annotations

from app.config import settings
from fastapi.testclient import TestClient

API = settings.api_v1_prefix


class TestDomainErrorMapping:
    def test_not_found_returns_404_not_found_code(self, client: TestClient) -> None:
        response = client.get(f"{API}/projects/does-not-exist")
        assert response.status_code == 404
        body = response.json()
        assert body["code"] == "not_found"
        assert "does-not-exist" in body["message"]

    def test_provider_not_found(self, client: TestClient) -> None:
        response = client.get(f"{API}/providers/ghost")
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"

    def test_asset_not_found(self, client: TestClient) -> None:
        response = client.get(f"{API}/assets/ghost")
        assert response.status_code == 404
        assert response.json()["code"] == "not_found"

    def test_service_validation_maps_to_422(self, client: TestClient) -> None:
        """Service 抛 ValidationError（如非法资产类型）应映射为 422。"""
        response = client.get(f"{API}/assets", params={"asset_type": "vehicle"})
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "validation_error"
        assert "vehicle" in body["message"]


class TestRequestValidation:
    def test_blank_project_name_returns_422(self, client: TestClient) -> None:
        response = client.post(f"{API}/projects", json={"name": ""})
        assert response.status_code == 422
        assert response.json()["code"] == "validation_error"

    def test_validation_details_are_json_safe(self, client: TestClient) -> None:
        """Pydantic 的 ctx 可能带 ValueError，响应必须可序列化。"""
        response = client.post(f"{API}/projects", json={"name": "   "})
        assert response.status_code == 422
        details = response.json()["details"]
        assert "errors" in details

    def test_invalid_json_body(self, client: TestClient) -> None:
        response = client.post(
            f"{API}/projects",
            content=b"not-json",
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422
