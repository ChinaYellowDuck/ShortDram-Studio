"""多模态模型配置 API 测试（含 API Key 加密落盘与脱敏）。"""

from __future__ import annotations

from app.config import settings
from app.models import ProviderConfig
from app.utils.security import ENC_PREFIX, decrypt_secret
from fastapi.testclient import TestClient
from sqlalchemy import select

API = f"{settings.api_v1_prefix}/providers"


class TestProviderCatalog:
    def test_catalog_contains_mock(self, client: TestClient) -> None:
        response = client.get(f"{API}/catalog")
        assert response.status_code == 200
        items = response.json()["items"]
        providers = {item["provider"] for item in items}
        assert "mock" in providers
        assert "openai" in providers
        assert "edge-tts" in providers

    def test_mock_requires_no_api_key(self, client: TestClient) -> None:
        items = client.get(f"{API}/catalog").json()["items"]
        mock = next(i for i in items if i["provider"] == "mock")
        assert mock["requires_api_key"] is False
        assert set(mock["categories"]) == {"text", "image", "video", "audio"}


class TestProviderCreate:
    def test_create_mock_config(self, client: TestClient) -> None:
        response = client.post(
            API,
            json={
                "name": "Mock 文本",
                "category": "text",
                "provider": "mock",
                "model_name": "mock-v1",
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["has_api_key"] is False
        assert body["api_key_masked"] == ""

    def test_api_key_is_encrypted_at_rest_and_masked(self, client: TestClient, db_session) -> None:  # noqa: ANN001
        secret = "sk-live-super-secret-key-1234"
        response = client.post(
            API,
            json={
                "name": "OpenAI 文本",
                "category": "text",
                "provider": "openai",
                "base_url": "https://api.openai.com/v1",
                "api_key": secret,
            },
        )
        assert response.status_code == 201
        body = response.json()

        # 响应中绝不出现明文或密文
        assert secret not in response.text
        assert ENC_PREFIX not in response.text
        assert body["api_key_masked"] == "******1234"
        assert body["has_api_key"] is True

        # 数据库中必须是密文
        stored = db_session.scalars(
            select(ProviderConfig).where(ProviderConfig.id == body["id"])
        ).one()
        assert stored.api_key is not None
        assert stored.api_key.startswith(ENC_PREFIX)
        assert secret not in stored.api_key
        assert decrypt_secret(stored.api_key) == secret

    def test_invalid_category_rejected(self, client: TestClient) -> None:
        response = client.post(
            API, json={"name": "x", "category": "smell", "provider": "mock"}
        )
        assert response.status_code == 422

    def test_blank_name_rejected(self, client: TestClient) -> None:
        response = client.post(API, json={"name": "  ", "category": "text", "provider": "mock"})
        assert response.status_code == 422

    def test_default_is_exclusive_per_category(self, client: TestClient) -> None:
        first = client.post(
            API,
            json={"name": "文本A", "category": "text", "provider": "mock", "is_default": True},
        ).json()
        second = client.post(
            API,
            json={"name": "文本B", "category": "text", "provider": "openai", "is_default": True},
        ).json()

        configs = client.get(API, params={"category": "text"}).json()
        defaults = [c for c in configs if c["is_default"]]
        assert len(defaults) == 1
        assert defaults[0]["id"] == second["id"]
        assert first["id"] != second["id"]

    def test_defaults_are_independent_across_categories(self, client: TestClient) -> None:
        client.post(
            API,
            json={"name": "文本", "category": "text", "provider": "mock", "is_default": True},
        )
        client.post(
            API,
            json={"name": "图片", "category": "image", "provider": "mock", "is_default": True},
        )
        for category in ("text", "image"):
            configs = client.get(API, params={"category": category}).json()
            assert len([c for c in configs if c["is_default"]]) == 1


class TestProviderReadUpdateDelete:
    def test_list_all_and_filtered(self, client: TestClient) -> None:
        for category in ("text", "image", "video", "audio"):
            client.post(
                API, json={"name": category, "category": category, "provider": "mock"}
            )
        assert len(client.get(API).json()) == 4
        assert len(client.get(API, params={"category": "audio"}).json()) == 1

    def test_list_invalid_category(self, client: TestClient) -> None:
        assert client.get(API, params={"category": "bad"}).status_code == 422

    def test_get_detail(self, client: TestClient) -> None:
        created = client.post(
            API, json={"name": "详情", "category": "text", "provider": "mock"}
        ).json()
        response = client.get(f"{API}/{created['id']}")
        assert response.status_code == 200
        assert response.json()["name"] == "详情"

    def test_get_missing_404(self, client: TestClient) -> None:
        assert client.get(f"{API}/nope").status_code == 404

    def test_update_api_key_rotates(self, client: TestClient) -> None:
        created = client.post(
            API,
            json={
                "name": "轮换",
                "category": "text",
                "provider": "openai",
                "api_key": "sk-old-1111",
            },
        ).json()
        response = client.patch(f"{API}/{created['id']}", json={"api_key": "sk-new-9999"})
        assert response.status_code == 200
        assert response.json()["api_key_masked"] == "******9999"

    def test_update_clears_api_key(self, client: TestClient) -> None:
        created = client.post(
            API,
            json={"name": "清除", "category": "text", "provider": "openai", "api_key": "sk-1234"},
        ).json()
        response = client.patch(f"{API}/{created['id']}", json={"api_key": None})
        assert response.json()["has_api_key"] is False

    def test_set_default_endpoint(self, client: TestClient) -> None:
        created = client.post(
            API,
            json={"name": "设为默认", "category": "video", "provider": "mock"},
        ).json()
        response = client.post(f"{API}/{created['id']}/default")
        assert response.status_code == 200
        assert response.json()["is_default"] is True

    def test_delete(self, client: TestClient) -> None:
        created = client.post(
            API, json={"name": "删除我", "category": "text", "provider": "openai"}
        ).json()
        assert client.delete(f"{API}/{created['id']}").status_code == 200
        assert client.get(f"{API}/{created['id']}").status_code == 404

    def test_delete_missing_404(self, client: TestClient) -> None:
        assert client.delete(f"{API}/nope").status_code == 404

    def test_cannot_delete_mock_default(self, client: TestClient) -> None:
        seeded = client.post(f"{API}/seed-mock").json()
        mock_default = next(c for c in seeded if c["category"] == "text" and c["is_default"])
        response = client.delete(f"{API}/{mock_default['id']}")
        assert response.status_code == 422
        assert "mock" in response.json()["message"]


class TestSeedMockDefaults:
    def test_seed_creates_four_categories(self, client: TestClient) -> None:
        configs = client.post(f"{API}/seed-mock").json()
        by_category = {c["category"]: c for c in configs if c["is_default"]}
        assert set(by_category) == {"text", "image", "video", "audio"}
        assert all(c["provider"] == "mock" for c in by_category.values())
        assert all(c["has_api_key"] is False for c in by_category.values())

    def test_seed_is_idempotent(self, client: TestClient) -> None:
        first = client.post(f"{API}/seed-mock").json()
        second = client.post(f"{API}/seed-mock").json()
        assert len(first) == len(second) == 4
