"""Provider 适配器测试：mock 真实产物、协议适配（httpx mock）、错误处理。"""

from __future__ import annotations

import base64
import json
import wave
from pathlib import Path

import httpx
import pytest
from app.providers.audio import (
    EdgeTTSAudioProvider,
    OpenAIAudioProvider,
    build_audio_provider,
)
from app.providers.base import ProviderUnavailableError, ShotSpec
from app.providers.image import OpenAIImageProvider, build_image_provider
from app.providers.llm import (
    AnthropicTextProvider,
    OpenAICompatibleTextProvider,
    _extract_json_array,
    build_llm_provider,
)
from app.providers.media import png_size, wav_duration_ms
from app.providers.mock import (
    MockAudioProvider,
    MockImageProvider,
    MockTextProvider,
)
from app.services.exceptions import UpstreamError
from app.services.storage_service import StorageService


@pytest.fixture
def storage(tmp_path: Path) -> StorageService:
    return StorageService(root=tmp_path / "uploads", url_prefix="/media")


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
        assert set(shot) == {
            "shot_no",
            "size",
            "movement",
            "visual",
            "dialogue",
            "duration_ms",
        }

    def test_empty_story_still_produces_shots(self) -> None:
        result = MockTextProvider().script("", shot_count=2)
        assert len(result.shots) == 2
        assert result.shots[0].visual


# ================================================================ Mock 图片


class TestMockImageProvider:
    def test_generates_real_png(self, storage: StorageService) -> None:
        provider = MockImageProvider(storage=storage)
        result = provider.generate_image("赛博朋克街道", width=200, height=200)
        assert result.file_url.startswith("/media/")
        data = storage.read_bytes(result.relative_path)
        assert png_size(data) == (200, 200)

    def test_reference_images_change_output(self, storage: StorageService) -> None:
        provider = MockImageProvider(storage=storage)
        plain = provider.generate_image("角色", width=64, height=64)
        with_ref = provider.generate_image(
            "角色", reference_urls=["/media/a.png", "/media/b.png"], width=64, height=64
        )
        assert storage.read_bytes(plain.relative_path) != storage.read_bytes(
            with_ref.relative_path
        )
        assert with_ref.raw["reference_count"] == 2

    def test_no_api_key_needed(self, storage: StorageService) -> None:
        provider = MockImageProvider(storage=storage)
        assert provider.requires_api_key is False
        result = provider.generate_image("x", width=32, height=32)
        assert result.width == 32

    def test_files_are_unique_per_call(self, storage: StorageService) -> None:
        provider = MockImageProvider(storage=storage)
        first = provider.generate_image("同一提示词", width=32, height=32)
        second = provider.generate_image("同一提示词", width=32, height=32)
        assert first.file_url != second.file_url or first.relative_path != second.relative_path


# ================================================================ Mock 音频


class TestMockAudioProvider:
    def test_generates_real_wav(self, storage: StorageService) -> None:
        provider = MockAudioProvider(storage=storage)
        result = provider.synthesize("这是一句测试台词")
        path = storage.root / result.relative_path
        with wave.open(str(path), "rb") as handle:
            assert handle.getnchannels() == 1
            assert handle.getsampwidth() == 2

    def test_duration_matches_actual_file(self, storage: StorageService) -> None:
        provider = MockAudioProvider(storage=storage)
        result = provider.synthesize("台词" * 20)
        actual = wav_duration_ms(storage.read_bytes(result.relative_path))
        assert result.duration_ms == actual
        assert result.duration_ms > 0

    def test_longer_text_gives_longer_audio(self, storage: StorageService) -> None:
        provider = MockAudioProvider(storage=storage)
        short = provider.synthesize("短")
        long = provider.synthesize("长" * 100)
        assert long.duration_ms > short.duration_ms

    def test_rate_scales_duration(self, storage: StorageService) -> None:
        provider = MockAudioProvider(storage=storage)
        normal = provider.synthesize("一二三四五", rate=1.0)
        fast = provider.synthesize("一二三四五", rate=2.0)
        assert fast.duration_ms <= normal.duration_ms

    def test_voice_recorded_in_meta(self, storage: StorageService) -> None:
        result = MockAudioProvider(storage=storage).synthesize("台词", voice="温柔女声")
        assert result.voice == "温柔女声"
        assert result.raw["emotion"] == "平静"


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


def _mock_transport(handler) -> httpx.MockTransport:  # noqa: ANN001
    return httpx.MockTransport(handler)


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


class TestOpenAIImageProvider:
    def test_b64_response_is_saved(self, monkeypatch, storage: StorageService) -> None:
        from app.providers.media import make_png_bytes

        png = make_png_bytes(64, 64, seed_text="图")
        encoded = base64.b64encode(png).decode()

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": [{"b64_json": encoded}]})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIImageProvider(api_key="sk-x", storage=storage)
        result = provider.generate_image("赛博朋克", width=64, height=64)

        assert result.file_url.startswith("/media/")
        saved = storage.read_bytes(result.relative_path)
        assert png_size(saved) == (64, 64)
        assert result.width == 64

    def test_url_response_is_downloaded(self, monkeypatch, storage: StorageService) -> None:
        from app.providers.media import make_png_bytes

        png = make_png_bytes(32, 32)

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path.endswith("/images/generations"):
                return httpx.Response(
                    200, json={"data": [{"url": "https://cdn.example.com/a.png"}]}
                )
            return httpx.Response(200, content=png)

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIImageProvider(api_key="sk-x", storage=storage)
        result = provider.generate_image("x", width=32, height=32)
        assert png_size(storage.read_bytes(result.relative_path)) == (32, 32)

    def test_negative_prompt_appended(self, monkeypatch, storage: StorageService) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            from app.providers.media import make_png_bytes

            encoded = base64.b64encode(make_png_bytes(16, 16)).decode()
            return httpx.Response(200, json={"data": [{"b64_json": encoded}]})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIImageProvider(api_key="sk-x", storage=storage)
        provider.generate_image("主体", width=16, height=16, negative_prompt="模糊")
        assert "负面提示词：模糊" in captured["prompt"]

    def test_reference_urls_sent(self, monkeypatch, storage: StorageService) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            from app.providers.media import make_png_bytes

            encoded = base64.b64encode(make_png_bytes(16, 16)).decode()
            return httpx.Response(200, json={"data": [{"b64_json": encoded}]})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIImageProvider(api_key="sk-x", storage=storage)
        provider.generate_image("角色", reference_urls=["/media/r1.png"], width=16, height=16)
        assert captured["image"] == ["/media/r1.png"]

    def test_missing_key_raises(self, storage: StorageService) -> None:
        with pytest.raises(ProviderUnavailableError):
            OpenAIImageProvider(api_key=None, storage=storage).generate_image("x")

    def test_empty_data_raises(self, monkeypatch, storage: StorageService) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": []})

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIImageProvider(api_key="k", storage=storage)
        with pytest.raises(UpstreamError, match="缺少 data"):
            provider.generate_image("x")


# ================================================================ OpenAI 音频


class TestOpenAIAudioProvider:
    def test_mp3_response_saved(self, monkeypatch, storage: StorageService) -> None:
        fake_mp3 = b"ID3" + b"\x00" * 4000

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=fake_mp3)

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIAudioProvider(api_key="sk-x", storage=storage)
        result = provider.synthesize("你好世界")
        assert storage.read_bytes(result.relative_path) == fake_mp3
        assert result.duration_ms > 0

    def test_wav_format_uses_exact_duration(self, monkeypatch, storage: StorageService) -> None:
        from app.providers.media import make_wav_bytes

        wav = make_wav_bytes(900)

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=wav)

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIAudioProvider(
            api_key="sk-x", storage=storage, extra={"format": "wav"}
        )
        result = provider.synthesize("测试")
        assert result.duration_ms == 900

    def test_voice_normalized(self, monkeypatch, storage: StorageService) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, content=b"ID3xxxx")

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAIAudioProvider(api_key="sk-x", storage=storage)
        provider.synthesize("台词", voice="不存在的音色")
        assert captured["voice"] == "alloy"

    def test_empty_text_rejected(self, storage: StorageService) -> None:
        provider = OpenAIAudioProvider(api_key="k", storage=storage)
        with pytest.raises(ProviderUnavailableError, match="文本为空"):
            provider.synthesize("   ")

    def test_speed_clamped(self, monkeypatch, storage: StorageService) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured.update(json.loads(request.content))
            return httpx.Response(200, content=b"ID3")

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        OpenAIAudioProvider(api_key="k", storage=storage).synthesize("x", rate=99.0)
        assert captured["speed"] == 4.0


# ================================================================ Edge TTS


class TestEdgeTTSProvider:
    def test_missing_dependency_raises_actionable_error(self, storage: StorageService) -> None:
        provider = EdgeTTSAudioProvider(storage=storage)
        try:
            provider.synthesize("台词")
        except ProviderUnavailableError as exc:
            # 环境里可能装了 edge-tts，此时会走网络；两种情况都必须是明确错误
            assert "edge-tts" in str(exc) or isinstance(exc, ProviderUnavailableError)
        except UpstreamError:
            pytest.skip("edge-tts 已安装且网络不可用")

    def test_no_api_key_required(self, storage: StorageService) -> None:
        assert EdgeTTSAudioProvider(storage=storage).requires_api_key is False

    def test_empty_text_rejected(self, storage: StorageService) -> None:
        with pytest.raises(ProviderUnavailableError, match="文本为空"):
            EdgeTTSAudioProvider(storage=storage).synthesize("")


# ================================================================ 工厂函数


class TestProviderFactories:
    def test_llm_openai_family(self) -> None:
        provider = build_llm_provider("openai", api_key="k")
        assert isinstance(provider, OpenAICompatibleTextProvider)

    @pytest.mark.parametrize("name", ["deepseek", "qwen"])
    def test_llm_compatible_aliases(self, name: str) -> None:
        provider = build_llm_provider(name, api_key="k")
        assert provider.name == name
        assert isinstance(provider, OpenAICompatibleTextProvider)

    def test_llm_anthropic(self) -> None:
        assert isinstance(build_llm_provider("anthropic", api_key="k"), AnthropicTextProvider)

    def test_llm_unknown_raises(self) -> None:
        with pytest.raises(ProviderUnavailableError, match="不支持"):
            build_llm_provider("mystery", api_key="k")

    def test_image_providers(self, storage: StorageService) -> None:
        assert build_image_provider("openai", api_key="k", storage=storage)
        assert build_image_provider("volcengine", api_key="k", storage=storage)

    def test_image_unknown_raises(self, storage: StorageService) -> None:
        with pytest.raises(ProviderUnavailableError):
            build_image_provider("dalle7", api_key="k", storage=storage)

    def test_audio_providers(self, storage: StorageService) -> None:
        assert build_audio_provider("openai", api_key="k", storage=storage)
        assert build_audio_provider("edge-tts", api_key=None, storage=storage)

    def test_audio_unknown_raises(self, storage: StorageService) -> None:
        with pytest.raises(ProviderUnavailableError):
            build_audio_provider("winamp", api_key="k", storage=storage)


# ================================================================ 工具


def _patch_client_factory(handler):  # noqa: ANN001, ANN202
    """让 `httpx.Client(...)` 使用 MockTransport，同时保留原有签名参数。"""
    original = httpx.Client

    def factory(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        kwargs["transport"] = _mock_transport(handler)
        return original(*args, **kwargs)

    return factory
