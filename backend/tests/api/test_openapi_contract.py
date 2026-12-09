"""OpenAPI 契约测试：确保 Milestone 1 交付的全部路由都已注册。"""

from __future__ import annotations

from fastapi.testclient import TestClient

EXPECTED_PATHS = {
    "/api/v1/health",
    "/api/v1/projects",
    "/api/v1/projects/{project_id}",
    "/api/v1/projects/{project_id}/viewport",
    "/api/v1/providers/catalog",
    "/api/v1/providers",
    "/api/v1/providers/seed-mock",
    "/api/v1/providers/{config_id}",
    "/api/v1/providers/{config_id}/default",
    "/api/v1/assets",
    "/api/v1/assets/upload",
    "/api/v1/assets/{asset_id}",
}


def test_all_milestone1_paths_registered(client: TestClient) -> None:
    paths = set(client.get("/api/openapi.json").json()["paths"])
    missing = EXPECTED_PATHS - paths
    assert not missing, f"缺少路由：{sorted(missing)}"


def test_openapi_title_and_version(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()
    assert schema["info"]["version"] == "1.0.0"
    assert "ShortDram Studio" in schema["info"]["title"]


def test_upload_endpoint_accepts_multipart(client: TestClient) -> None:
    schema = client.get("/api/openapi.json").json()
    content = schema["paths"]["/api/v1/assets/upload"]["post"]["requestBody"]["content"]
    assert "multipart/form-data" in content


def test_api_key_never_in_openapi_schema(client: TestClient) -> None:
    """响应模型只暴露 api_key_masked，不暴露 api_key。"""
    schema = client.get("/api/openapi.json").json()
    provider_schema = schema["components"]["schemas"]["ProviderConfigRead"]
    assert "api_key_masked" in provider_schema["properties"]
    assert "api_key" not in provider_schema["properties"]
