"""LLM 供应商适配器：OpenAI 兼容协议 + Anthropic Messages API。

覆盖：OpenAI / DeepSeek / 通义千问 / MiniMax 等 OpenAI 兼容端点，
以及 Anthropic Claude 原生 Messages 协议。

设计：纯 httpx 同步调用（路由层为普通 def，天然在线程池中执行），
网络/协议错误统一转 `UpstreamError`，由全局处理器转 502。
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx
from app.providers.base import (
    ProviderUnavailableError,
    ScriptResult,
    ShotSpec,
    TextProvider,
    TextResult,
)
from app.providers.llm_novel import NovelCapabilityMixin
from app.services.exceptions import UpstreamError

DEFAULT_OPENAI_BASE = "https://api.openai.com/v1"
DEFAULT_ANTHROPIC_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"

#: 要求模型输出的分镜 JSON 结构说明
SCRIPT_SYSTEM_PROMPT = (
    "你是一名专业的影视分镜师。请把用户提供的故事梗概拆解为结构化分镜，"
    "严格只输出 JSON 数组，不要输出任何解释或 Markdown 代码块。"
    "每个元素必须包含字段："
    '{"shot_no": 整数序号, "size": "景别(远景/全景/中景/近景/特写)", '
    '"movement": "运镜(固定/推镜/拉镜/摇镜/跟拍/环绕)", '
    '"visual": "画面描述", "dialogue": "台词，可为空字符串", "duration_ms": 整数毫秒, '
    '"characters": ["本镜头出场人物名"], "scene": "本镜头场景名"}。'
    "characters 只填已在故事中出现的人物名，scene 填一个场景短名（如：深夜天台）。"
)


def _extract_json_array(text: str) -> list[dict[str, Any]]:
    """从模型输出中稳健地抽取 JSON 数组（容忍 ```json 包裹与前后废话）。"""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, list):
            return [item for item in parsed if isinstance(item, dict)]
        if isinstance(parsed, dict):
            for key in ("shots", "data", "items", "result"):
                value = parsed.get(key)
                if isinstance(value, list):
                    return [item for item in value if isinstance(item, dict)]
    except json.JSONDecodeError:
        pass

    # 退回：抓取第一个 [ ... ] 片段
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start >= 0 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, list):
                return [item for item in parsed if isinstance(item, dict)]
        except json.JSONDecodeError:
            pass
    return []


def _shots_from_payloads(payloads: list[dict[str, Any]]) -> list[ShotSpec]:
    shots: list[ShotSpec] = []
    for index, item in enumerate(payloads):
        raw_chars = item.get("characters")
        characters = (
            [str(c).strip() for c in raw_chars if str(c).strip()]
            if isinstance(raw_chars, list)
            else []
        )
        shots.append(
            ShotSpec(
                shot_no=int(item.get("shot_no") or index + 1),
                size=str(item.get("size") or "中景"),
                movement=str(item.get("movement") or "固定"),
                visual=str(item.get("visual") or ""),
                dialogue=str(item.get("dialogue") or ""),
                duration_ms=int(item.get("duration_ms") or 3000),
                characters=characters,
                scene=str(item.get("scene") or "").strip(),
            )
        )
    return shots


def _raise_upstream(provider: str, response: httpx.Response) -> None:
    """把非 2xx 的供应商响应转成 UpstreamError（含截断的响应体）。"""
    body = response.text[:400]
    raise UpstreamError(
        f"{provider} 调用失败（HTTP {response.status_code}）",
        details={"provider": provider, "status": response.status_code, "body": body},
    )


# ================================================================ OpenAI 兼容


class OpenAICompatibleTextProvider(NovelCapabilityMixin, TextProvider):
    """OpenAI Chat Completions 兼容协议（OpenAI / DeepSeek / Qwen / MiniMax）。"""

    name = "openai"

    def _ask(self, system: str, user: str) -> str:
        """供 NovelCapabilityMixin 调用：单轮 system+user 对话。"""
        return self._chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.5,
            max_tokens=4096,
        )

    def _endpoint(self) -> str:
        base = self.base_url or DEFAULT_OPENAI_BASE
        return f"{base}/chat/completions"

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._require_key()}",
            "Content-Type": "application/json",
        }

    def _chat(self, messages: list[dict[str, str]], *, temperature: float, max_tokens: int) -> str:
        payload = {
            "model": self.model_name or "gpt-4o-mini",
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                response = client.post(self._endpoint(), headers=self._headers(), json=payload)
        except httpx.HTTPError as exc:
            raise UpstreamError(
                f"{self.name} 网络请求失败：{exc}", details={"provider": self.name}
            ) from exc

        if response.status_code >= 400:
            _raise_upstream(self.name, response)

        data = response.json()
        choices = data.get("choices") or []
        if not choices:
            raise UpstreamError(
                f"{self.name} 返回结构异常：缺少 choices",
                details={"provider": self.name},
            )
        message = choices[0].get("message") or {}
        return str(message.get("content") or "")

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> TextResult:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        text = self._chat(messages, temperature=temperature, max_tokens=max_tokens)
        return TextResult(
            text=text,
            model=self.model_name or "gpt-4o-mini",
            usage={"provider": self.name},
            raw={"endpoint": self._endpoint()},
        )

    def script(
        self,
        story: str,
        *,
        shot_count: int = 4,
        style: str = "悬疑反转短剧",
    ) -> ScriptResult:
        user_prompt = (
            f"风格：{style}\n镜头数量：{shot_count}\n故事梗概：{story}\n"
            f"请输出 {shot_count} 个镜头的 JSON 数组。"
        )
        text = self._chat(
            [
                {"role": "system", "content": SCRIPT_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.4,
            max_tokens=2048,
        )
        payloads = _extract_json_array(text)
        if not payloads:
            raise UpstreamError(
                "模型未返回可解析的分镜 JSON",
                details={"provider": self.name, "raw": text[:400]},
            )
        shots = _shots_from_payloads(payloads)
        return ScriptResult(
            synopsis=f"【{style}】{story[:80]}",
            shots=shots,
            model=self.model_name or "gpt-4o-mini",
            raw={"provider": self.name, "raw_text": text[:1000]},
        )


# ================================================================ Anthropic


class AnthropicTextProvider(NovelCapabilityMixin, TextProvider):
    """Anthropic Claude Messages API。"""

    name = "anthropic"

    def _ask(self, system: str, user: str) -> str:
        """供 NovelCapabilityMixin 调用：单轮 system+user 对话。"""
        return self._messages(user, system, 4096, 0.5)

    def _endpoint(self) -> str:
        base = self.base_url or DEFAULT_ANTHROPIC_BASE
        return f"{base}/v1/messages"

    def _headers(self) -> dict[str, str]:
        return {
            "x-api-key": self._require_key(),
            "anthropic-version": ANTHROPIC_VERSION,
            "Content-Type": "application/json",
        }

    def _messages(
        self, prompt: str, system: str | None, max_tokens: int, temperature: float
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.model_name or "claude-3-5-sonnet-latest",
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            payload["system"] = system

        try:
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                response = client.post(self._endpoint(), headers=self._headers(), json=payload)
        except httpx.HTTPError as exc:
            raise UpstreamError(
                f"{self.name} 网络请求失败：{exc}", details={"provider": self.name}
            ) from exc

        if response.status_code >= 400:
            _raise_upstream(self.name, response)

        data = response.json()
        blocks = data.get("content") or []
        parts = [
            str(block.get("text") or "")
            for block in blocks
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        if not parts:
            raise UpstreamError(
                f"{self.name} 返回结构异常：缺少 content",
                details={"provider": self.name},
            )
        return "\n".join(parts)

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> TextResult:
        text = self._messages(prompt, system, max_tokens, temperature)
        return TextResult(
            text=text,
            model=self.model_name or "claude-3-5-sonnet-latest",
            usage={"provider": self.name},
            raw={"endpoint": self._endpoint()},
        )

    def script(
        self,
        story: str,
        *,
        shot_count: int = 4,
        style: str = "悬疑反转短剧",
    ) -> ScriptResult:
        text = self._messages(
            f"风格：{style}\n镜头数量：{shot_count}\n故事梗概：{story}",
            SCRIPT_SYSTEM_PROMPT,
            2048,
            0.4,
        )
        payloads = _extract_json_array(text)
        if not payloads:
            raise UpstreamError(
                "模型未返回可解析的分镜 JSON",
                details={"provider": self.name, "raw": text[:400]},
            )
        return ScriptResult(
            synopsis=f"【{style}】{story[:80]}",
            shots=_shots_from_payloads(payloads),
            model=self.model_name or "claude-3-5-sonnet-latest",
            raw={"provider": self.name, "raw_text": text[:1000]},
        )


def build_llm_provider(
    provider: str,
    *,
    api_key: str | None,
    base_url: str | None = None,
    model_name: str | None = None,
    extra: dict[str, Any] | None = None,
) -> TextProvider:
    """按供应商标识构造 LLM Provider。"""
    key = (provider or "").strip().lower()

    if key in {"openai", "deepseek", "qwen", "minimax", "azure-openai", "openai-compatible"}:
        default_base = {
            "deepseek": "https://api.deepseek.com/v1",
            "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "minimax": "https://api.minimax.chat/v1",
        }.get(key, DEFAULT_OPENAI_BASE)
        instance = OpenAICompatibleTextProvider(
            api_key=api_key,
            base_url=base_url or default_base,
            model_name=model_name,
            extra=extra,
        )
        instance.name = key
        return instance

    if key in {"anthropic", "claude"}:
        instance = AnthropicTextProvider(
            api_key=api_key,
            base_url=base_url or DEFAULT_ANTHROPIC_BASE,
            model_name=model_name,
            extra=extra,
        )
        instance.name = "anthropic"
        return instance

    raise ProviderUnavailableError(
        f"不支持的文本供应商：{provider}",
        details={"provider": provider, "supported": ["openai", "anthropic", "deepseek", "qwen"]},
    )


__all__ = [
    "AnthropicTextProvider",
    "OpenAICompatibleTextProvider",
    "SCRIPT_SYSTEM_PROMPT",
    "build_llm_provider",
]
