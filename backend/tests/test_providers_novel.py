"""小说改编与提示词提炼 Provider 测试（v1.1-2）。

覆盖：
- MockTextProvider：novel_to_script / extract_prompts(character|asset) /
  带 characters·scene 的 script；
- OpenAICompatibleTextProvider / AnthropicTextProvider：JSON 解析、缺字段兜底、协议调用；
- ShotSpec.to_dict 的向后兼容。
"""

from __future__ import annotations

import json

import httpx
from app.providers.base import PromptAssetSpec, PromptExtractionResult, ShotSpec
from app.providers.llm import (
    SCRIPT_SYSTEM_PROMPT,
    AnthropicTextProvider,
    OpenAICompatibleTextProvider,
    _shots_from_payloads,
)
from app.providers.llm_novel import (
    ASSET_PROMPT_SYSTEM,
    NOVEL_TO_SCRIPT_SYSTEM_PROMPT,
    build_extract_prompt,
    build_extraction_result,
    build_novel_prompt,
    parse_prompt_items,
)
from app.providers.mock import MockTextProvider


def _patch_client_factory(handler):
    original = httpx.Client

    def factory(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return original(*args, **kwargs)

    return factory


# ================================================================ ShotSpec 扩展


class TestShotSpecExtensions:
    def test_defaults_are_backward_compatible(self) -> None:
        shot = ShotSpec(shot_no=1, visual="画面")
        payload = shot.to_dict()
        assert payload["characters"] == []
        assert payload["scene"] == ""
        # 原有字段保持不变
        assert payload["shot_no"] == 1
        assert payload["visual"] == "画面"

    def test_to_dict_includes_characters_and_scene(self) -> None:
        shot = ShotSpec(shot_no=2, characters=["林夏", "顾言"], scene="深夜天台")
        payload = shot.to_dict()
        assert payload["characters"] == ["林夏", "顾言"]
        assert payload["scene"] == "深夜天台"

    def test_parse_shots_from_payload_extracts_new_fields(self) -> None:
        shots = _shots_from_payloads(
            [
                {"shot_no": 1, "visual": "v1", "characters": ["林夏"], "scene": "天台"},
                {"shot_no": 2, "visual": "v2", "characters": "not-a-list", "scene": 123},
                {"shot_no": 3, "visual": "v3"},
            ]
        )
        assert shots[0].characters == ["林夏"]
        assert shots[0].scene == "天台"
        assert shots[1].characters == []
        assert shots[1].scene == "123"
        assert shots[2].characters == []
        assert shots[2].scene == ""

    def test_schema_describes_new_fields(self) -> None:
        assert "characters" in SCRIPT_SYSTEM_PROMPT
        assert "scene" in SCRIPT_SYSTEM_PROMPT


# ================================================================ Mock novel_to_script


class TestMockNovelToScript:
    def test_returns_structured_script(self) -> None:
        provider = MockTextProvider()
        result = provider.novel_to_script(
            "林夏推开天台的门。顾言：你终于来了。深夜天台的风很冷。",
            style="悬疑反转短剧",
            episode_count=2,
            target_duration_sec=60,
        )
        text = result.text
        assert "【剧名】" in text
        assert "== 第 1 集 ==" in text
        assert "== 第 2 集 ==" in text
        assert "【反转】" in text
        assert "【卡点】" in text
        assert "场景：" in text

    def test_scene_headers_are_well_formed(self) -> None:
        result = MockTextProvider().novel_to_script("林夏走进走廊。", episode_count=1)
        assert "第1场" in result.text
        assert "| 场景：" in result.text
        assert "| 人物：" in result.text

    def test_deterministic_same_input(self) -> None:
        provider = MockTextProvider()
        a = provider.novel_to_script("同样的输入故事", style="悬疑")
        b = provider.novel_to_script("同样的输入故事", style="悬疑")
        assert a.text == b.text

    def test_empty_novel_still_produces_text(self) -> None:
        result = MockTextProvider().novel_to_script("")
        assert result.text.strip()
        assert "【剧名】" in result.text

    def test_episode_count_scales_sections(self) -> None:
        one = MockTextProvider().novel_to_script("故事", episode_count=1, target_duration_sec=45)
        three = MockTextProvider().novel_to_script("故事", episode_count=3, target_duration_sec=45)
        assert "== 第 1 集 ==" in one.text
        assert "== 第 3 集 ==" in three.text
        assert "== 第 2 集 ==" not in one.text


# ================================================================ Mock extract_prompts


class TestMockExtractPrompts:
    def test_character_extraction(self) -> None:
        provider = MockTextProvider()
        script = "林夏推开门。顾言：你终于来了。"
        result = provider.extract_prompts(script, kind="character")
        assert isinstance(result, PromptExtractionResult)
        assert len(result.items) >= 1
        assert all(item.asset_type == "character" for item in result.items)
        assert all(item.name for item in result.items)
        assert all(item.prompt for item in result.items)
        assert all(item.visual_anchor for item in result.items)
        assert "人物" in result.summary

    def test_asset_extraction_covers_scenes_and_props(self) -> None:
        provider = MockTextProvider()
        script = "深夜天台上，顾言把银色怀表握在掌心。走廊尽头的灯灭了。"
        result = provider.extract_prompts(script, kind="asset")
        types = {item.asset_type for item in result.items}
        assert types <= {"scene", "prop"}
        assert "scene" in types
        names = {item.name for item in result.items}
        assert "天台" in names or "走廊" in names

    def test_asset_extraction_falls_back_when_empty(self) -> None:
        result = MockTextProvider().extract_prompts("没有任何场景线索", kind="asset")
        assert len(result.items) >= 1
        assert result.items[0].asset_type == "scene"

    def test_summary_lists_items(self) -> None:
        result = MockTextProvider().extract_prompts("林夏：你好。", kind="character")
        assert "共提炼" in result.summary
        assert "1." in result.summary

    def test_items_are_serializable(self) -> None:
        result = MockTextProvider().extract_prompts("林夏：你好。", kind="character")
        payload = [item.to_dict() for item in result.items]
        text = json.dumps(payload, ensure_ascii=False)
        assert "asset_type" in text
        assert "visual_anchor" in text


# ================================================================ Mock script 扩展


class TestMockScriptCharactersScene:
    def test_shots_carry_characters_and_scene(self) -> None:
        provider = MockTextProvider()
        result = provider.script("林夏推开天台的门。顾言：你终于来了。", shot_count=2)
        payloads = [shot.to_dict() for shot in result.shots]
        assert all("characters" in payload for payload in payloads)
        assert all("scene" in payload for payload in payloads)
        assert all(isinstance(payload["characters"], list) for payload in payloads)
        assert any(payload["scene"] for payload in payloads)


# ================================================================ LLM 解析器


class TestParsePromptItems:
    def test_character_items_forced_type(self) -> None:
        text = json.dumps(
            [
                {
                    "name": "林夏",
                    "asset_type": "scene",
                    "description": "女主",
                    "visual_anchor": "黑色短发",
                    "prompt": "三视图",
                    "tags": ["定妆"],
                }
            ]
        )
        items = parse_prompt_items(text, kind="character", extract_json_array=_arr)
        assert len(items) == 1
        assert items[0].asset_type == "character"
        assert items[0].tags == ["定妆"]

    def test_asset_type_validated(self) -> None:
        text = json.dumps(
            [
                {"name": "天台", "asset_type": "scene"},
                {"name": "怀表", "asset_type": "prop"},
                {"name": "奇怪", "asset_type": "character"},
            ]
        )
        items = parse_prompt_items(text, kind="asset", extract_json_array=_arr)
        assert [item.asset_type for item in items] == ["scene", "prop", "scene"]

    def test_missing_name_gets_fallback(self) -> None:
        items = parse_prompt_items('[{"prompt": "p"}]', kind="character", extract_json_array=_arr)
        assert items[0].name.startswith("未命名角色")

    def test_malformed_text_returns_empty(self) -> None:
        assert parse_prompt_items("完全不是 JSON", kind="asset", extract_json_array=_arr) == []

    def test_extraction_result_summary(self) -> None:
        items = [
            PromptAssetSpec(name="林夏", visual_anchor="黑发"),
            PromptAssetSpec(name="顾言", visual_anchor=""),
        ]
        result = build_extraction_result(items, kind="character", model="m", raw_text="raw")
        assert "共提炼 2 个人物" in result.summary
        assert "林夏" in result.summary
        assert result.model == "m"

    def test_prompts_include_kind(self) -> None:
        assert "人物" in build_extract_prompt("剧本", kind="character", style="")
        assert "场景与道具" in build_extract_prompt("剧本", kind="asset", style="")
        prompt = build_novel_prompt(
            "小说", style="悬疑", episode_count=2, target_duration_sec=90
        )
        assert "悬疑" in prompt


def _arr(text: str):
    from app.providers.llm import _extract_json_array

    return _extract_json_array(text)


# ================================================================ LLM 端到端协议


class TestOpenAINovelCapabilities:
    def test_novel_to_script_uses_script_prompt(self, monkeypatch) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            captured["messages"] = body["messages"]
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": "【剧名】测试剧\n第1场 | 场景：天台"}}]},
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-x", model_name="gpt-4o-mini")
        result = provider.novel_to_script("原始小说", style="悬疑", episode_count=1)

        assert "【剧名】" in result.text
        assert captured["messages"][0]["content"] == NOVEL_TO_SCRIPT_SYSTEM_PROMPT
        assert "原始小说" in captured["messages"][1]["content"]

    def test_extract_prompts_parses_json_items(self, monkeypatch) -> None:
        payload = [
            {
                "name": "女主角·林夏",
                "asset_type": "character",
                "visual_anchor": "黑色短发，米色风衣",
                "prompt": "三视图定妆照",
                "description": "女主",
                "tags": ["定妆"],
            }
        ]

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(payload, ensure_ascii=False)
                            }
                        }
                    ]
                },
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-x", model_name="gpt-4o-mini")
        result = provider.extract_prompts("剧本正文", kind="character")

        assert len(result.items) == 1
        assert result.items[0].name == "女主角·林夏"
        assert result.items[0].visual_anchor == "黑色短发，米色风衣"
        assert "人物" in result.summary

    def test_extract_prompts_tolerates_non_json(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "抱歉我无法输出 JSON"}}]}
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-x")
        result = provider.extract_prompts("剧本", kind="asset")
        assert result.items == []
        assert "未能" in result.summary

    def test_script_prompt_mentions_characters(self, monkeypatch) -> None:
        captured: dict = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    [
                                        {
                                            "shot_no": 1,
                                            "visual": "x",
                                            "characters": ["林夏"],
                                            "scene": "天台",
                                        }
                                    ]
                                )
                            }
                        }
                    ]
                },
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = OpenAICompatibleTextProvider(api_key="sk-x")
        result = provider.script("故事", shot_count=1)
        assert result.shots[0].characters == ["林夏"]
        assert result.shots[0].scene == "天台"


class TestAnthropicNovelCapabilities:
    def test_novel_to_script(self, monkeypatch) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            assert body["system"] == NOVEL_TO_SCRIPT_SYSTEM_PROMPT
            return httpx.Response(
                200, json={"content": [{"type": "text", "text": "【剧名】Claude 改编"}]}
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = AnthropicTextProvider(api_key="sk-ant", model_name="claude-3-5-sonnet-latest")
        result = provider.novel_to_script("小说原文")
        assert "【剧名】" in result.text

    def test_extract_prompts_parses_items(self, monkeypatch) -> None:
        payload = [{"name": "深夜天台", "asset_type": "scene", "visual_anchor": "混凝土"}]

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            assert body["system"] == ASSET_PROMPT_SYSTEM
            return httpx.Response(
                200, json={"content": [{"type": "text", "text": json.dumps(payload)}]}
            )

        monkeypatch.setattr(httpx, "Client", _patch_client_factory(handler))
        provider = AnthropicTextProvider(api_key="sk-ant")
        result = provider.extract_prompts("剧本", kind="asset")
        assert result.items[0].name == "深夜天台"
        assert result.items[0].asset_type == "scene"


__all__ = []
