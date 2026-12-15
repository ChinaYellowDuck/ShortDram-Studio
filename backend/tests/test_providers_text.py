"""LLM 文本供应商测试：Mock 文本/拆镜、JSON 抽取、OpenAI 兼容与 Anthropic。"""

from __future__ import annotations

import json

import httpx
import pytest
from app.providers.base import ProviderUnavailableError, ShotSpec
from app.providers.llm import (
    AnthropicTextProvider,
    OpenAICompatibleTextProvider,
    _extract_json_array,
)
from app.providers.mock import MockTextProvider
from app.services.exceptions import UpstreamError


def _mock_transport(handler) -> httpx.MockTransport:
    return httpx.MockTransport(handler)


def _patch_client_factory(handler):
    """让 httpx.Client(...) 使用 MockTransport，同时保留原有签名参数。"""
    original = httpx.Client

    def factory(*args, **kwargs):
        kwargs["transport"] = _mock_transport(handler)
        return original(*args, **kwargs)

    return factory


# ================================================================ Mock 文本


class TestMockTextProvider:
    def test_complete_returns_deterministic_text(self) -> None:
        provider = MockTextProvider()
        a = provider.complete("写一个悬疑开场")
        b = provider.complete("写一个悬疑开场")
        assert a.text == b.text
        assert "悬疑开场" in a.text
        assert a.usage["prompt_chars"] > 0

    def test_complete_with_system(self) -> None:
        provider = MockTextProvider()
        result = provider.complete("续写", system="你是编剧")
        assert "system" in result.text

    def test_script_returns_structured_shots(self) -> None:
        provider = MockTextProvider()
        result = provider.script("深夜，他推开那扇门。门外空无一人。", shot_count=3)
        assert len(result.shots) == 3
        assert all(isinstance(shot, ShotSpec) for shot in result.shots)
        assert [shot.shot_no for shot in result.shots] == [1, 2, 3]

    def test_script_first_shot_is_wide_establishing(self) -> None:
        result = MockTextProvider().script("故事", shot_count=4)
        assert result.shots[0].size == "全景"
        assert result.shots[0].movement == "推镜"

    def test_script_last_shot_is_close_up(self) -> None:
        result = MockTextProvider().script("故事", shot_count=5)
        assert result.shots[-1].size == "特写"

    def test_script_is_deterministic(self) -> None:
        a = MockTextProvider().script("同一故事", shot_count=4)
        b = MockTextProvider().script("同一故事", shot_count=4)
        assert [s.visual for s in a.shots] == [s.visual for s in b.shots]

    @pytest.mark.parametrize("count", [1, 2, 6, 20])
    def test_script_shot_count(self, count: int) -> None:
        assert len(MockTextProvider().script("故事", shot_count=count).shots) == count

    def test_script_count_clamped(self) -> None:
        assert len(MockTextProvider().script("故事", shot_count=999).shots) <= 20

    def test_shot_to_dict_has_all_fields(self) -> None:
        shot = MockTextProvider().script("故事", shot_count=1).shots[0].to_dict()
        # v1.1-2 起新增 characters / scene，用于分镜自动引用角色/场景定妆图
        assert set(shot) == {
            "shot_no",
            "size",
            "movement",
            "visual",
            "dialogue",
            "duration_ms",
            "characters",
            "scene",
        }

    def test_empty_story_still_produces_shots(self) -> None:
        result = MockTextProvider().script("", shot_count=2)
        assert len(result.shots) == 2
        assert result.shots[0].visual


# ================================================================ JSON 抽取


class TestExtractJsonArray:
    def test_plain_array(self) -> None:
        payload = '[{"shot_no": 1, "visual": "开场"}]'
        assert _extract_json_array(payload) == [{"shot_no": 1, "visual": "开场"}]

    def test_fenced_code_block(self) -> None:
        payload = '```json\n[{"shot_no": 1}]\n```'
        assert _extract_json_array(payload) == [{"shot_no": 1}]

    def test_wrapped_in_object(self) -> None:
        payload = '{"shots": [{"shot_no": 2}]}'
        assert _extract_json_array(payload) == [{"shot_no": 2}]

    def test_with_prose_around(self) -> None:
        payload = '这是分镜：[{"shot_no": 1, "visual": "x"}] 希望有帮助'
        result = _extract_json_array(payload)
        assert result and result[0]["shot_no"] == 1

    def test_invalid_returns_empty(self) -> None:
        assert _extract_json_array("完全没有 JSON") == []

    def test_empty_string(self) -> None:
        assert _extract_json_array("") == []


# ================================================================ OpenAI 文本


class TestOpenAITextProvider:
    def test_complete_parses_response(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers["Authorization"].startswith("Bearer ")
            body = json.loads(request.content)
            assert body["messages"][-1]["content"] == "你好"
            return httpx.Response(200, json={"choices": [{"message": {"content": "你好呀"}}]})

        provider = OpenAICompatibleTextProvider(api_key="sk-test", model_name="gpt-4o-mini")
        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))

        result = provider.complete("你好")
        assert result.text == "你好呀"
        assert result.model == "gpt-4o-mini"

    def test_complete_with_system_prompt(self, monkeypatch) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-test")
        provider.complete("问题", system="你是助手")
        assert captured["messages"][0]["role"] == "system"

    def test_missing_key_raises(self) -> None:
        provider = OpenAICompatibleTextProvider(api_key=None)
        with pytest.raises(ProviderUnavailableError, match="需要 API Key"):
            provider.complete("hi")

    def test_http_error_becomes_upstream(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, text="rate limited")

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-test")
        with pytest.raises(UpstreamError, match="HTTP 429"):
            provider.complete("hi")

    def test_malformed_response_raises(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"choices": []})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-test")
        with pytest.raises(UpstreamError, match="缺少 choices"):
            provider.complete("hi")

    def test_script_parses_shots(self, monkeypatch) -> None:
        shots_json = json.dumps(
            [
                {
                    "shot_no": 1,
                    "size": "全景",
                    "movement": "推镜",
                    "visual": "门开",
                    "duration_ms": 3000,
                },
                {
                    "shot_no": 2,
                    "size": "特写",
                    "movement": "固定",
                    "visual": "眼睛",
                    "duration_ms": 2000,
                },
            ]
        )

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"choices": [{"message": {"content": shots_json}}]})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-test")
        result = provider.script("故事", shot_count=2)
        assert len(result.shots) == 2
        assert result.shots[1].size == "特写"

    def test_script_unparseable_raises(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"choices": [{"message": {"content": "抱歉我做不到"}}]})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-test")
        with pytest.raises(UpstreamError, match="未返回可解析"):
            provider.script("故事")


class TestAnthropicTextProvider:
    def test_complete_parses_content_blocks(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.headers["x-api-key"] == "key-123"
            assert "anthropic-version" in request.headers
            return httpx.Response(
                200,
                json={"content": [{"type": "text", "text": "Claude 回复"}]},
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = AnthropicTextProvider(api_key="key-123")
        assert provider.complete("hi").text == "Claude 回复"

    def test_system_goes_to_top_level(self, monkeypatch) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        AnthropicTextProvider(api_key="k").complete("q", system="系统指令")
        assert captured["system"] == "系统指令"
        assert captured["messages"][0]["role"] == "user"

    def test_ignores_non_text_blocks(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "content": [
                        {"type": "tool_use", "id": "x"},
                        {"type": "text", "text": "正文"},
                    ]
                },
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        assert AnthropicTextProvider(api_key="k").complete("q").text == "正文"


# ================================================================ OpenAI 图片
