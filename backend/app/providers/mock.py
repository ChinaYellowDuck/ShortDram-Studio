"""内置 Mock 供应商。

目标：**零外部 Key、零第三方依赖**即可跑通全链路，并且产物是真实可解析的媒体文件
（PNG / WAV 由 `media.py` 纯标准库生成后落到 StorageService）。

LLM 部分是确定性的模板/启发式拆镜，保证单测可断言、体验可演示。
"""

from __future__ import annotations

import random
import re
from collections.abc import Sequence

from app.providers.base import (
    AudioProvider,
    AudioResult,
    ImageProvider,
    ImageResult,
    PromptExtractionResult,
    ScriptResult,
    ShotSpec,
    TextProvider,
    TextResult,
)
from app.providers.media import make_png_bytes, make_wav_bytes, wav_duration_ms
from app.providers.mock_novel import (
    mock_extract_prompts,
    mock_novel_to_script,
    mock_shot_narrative,
)
from app.services.storage_service import StorageService, get_storage_service
from app.utils.logger import logger

# 景别 / 运镜候选池，用于 mock 拆镜
SHOT_SIZES: tuple[str, ...] = ("远景", "全景", "中景", "近景", "特写")
CAMERA_MOVES: tuple[str, ...] = ("固定", "推镜", "拉镜", "摇镜", "跟拍", "环绕")


def _clean_story(story: str) -> str:
    """清洗上游文本中的元信息：去掉 Mock 扩写前缀与说明尾巴。

    上游文本节点运行后可能带回「【Mock 扩写】…—— 以上由内置 Mock…」这类包装文字，
    直接拿来拆镜会把噪声写进画面描述。
    """
    text = re.sub(r"【Mock 扩写】关于「[^」]*」[:：]?", "", story or "")
    text = re.sub(r"【[^】]{0,20}Mock[^】]*】", "", text)
    text = re.sub(r"——?\s*以上由内置 Mock.*$", "", text, flags=re.DOTALL)
    text = re.sub(r"（system:.*?）", "", text)
    return text.strip()


def _strip_prompt(text: str, limit: int = 60) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    return cleaned[:limit] if cleaned else "未命名画面"


class MockTextProvider(TextProvider):
    """确定性文本 / 拆镜实现。"""

    name = "mock"
    requires_api_key = False

    def complete(
        self,
        prompt: str,
        *,
        system: str | None = None,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> TextResult:
        topic = _strip_prompt(prompt, 80)
        body = (
            f"【Mock 扩写】关于「{topic}」：\n"
            f"夜色压下来，镜头从窗外缓慢推进。人物停在门口，呼吸压得极轻，"
            f"他知道接下来的一句话会改变一切。\n"
            f"—— 以上由内置 Mock 供应商生成，用于无 Key 演示与自动化测试。"
        )
        if system:
            body = f"{body}\n（system: {_strip_prompt(system, 40)}）"
        return TextResult(
            text=body,
            model=self.model_name or "mock-v1",
            usage={"prompt_chars": len(prompt), "completion_chars": len(body)},
            raw={"provider": self.name, "max_tokens": max_tokens, "temperature": temperature},
        )

    def script(
        self,
        story: str,
        *,
        shot_count: int = 4,
        style: str = "悬疑反转短剧",
    ) -> ScriptResult:
        story = _clean_story(story)
        shot_count = max(1, min(int(shot_count), 20))

        # 用故事文本做稳定随机种子：同输入必得同输出，便于断言
        rng = random.Random(f"{style}:{story}:{shot_count}")

        # 从故事里抽取短句作为画面骨架；无内容则用通用描述
        fragments = [seg for seg in re.split(r"[。！？；\n,，]", story) if seg.strip()]
        base = fragments[0].strip()[:40] if fragments else "夜色中的门廊"

        shots: list[ShotSpec] = []
        for index in range(shot_count):
            size = SHOT_SIZES[min(index, len(SHOT_SIZES) - 1)]
            move = rng.choice(CAMERA_MOVES)
            if index == 0:
                size = "全景"
                move = "推镜"
            elif index == shot_count - 1:
                size = "特写"
                move = "推镜"

            fragment = fragments[index % len(fragments)] if fragments else base
            visual = f"{size}·{move}：{_strip_prompt(fragment or base, 46)}"
            dialogue = "" if index % 3 == 2 else f"台词 {index + 1}：这一切早有预兆。"
            characters, scene = mock_shot_narrative(story, index=index, shot_count=shot_count)

            shots.append(
                ShotSpec(
                    shot_no=index + 1,
                    size=size,
                    movement=move,
                    visual=visual,
                    dialogue=dialogue,
                    duration_ms=rng.choice((2600, 3000, 3400)),
                    characters=characters,
                    scene=scene,
                )
            )

        synopsis = (
            f"【{style}】{base}。"
            f"共拆解 {len(shots)} 个镜头，含景别与运镜建议（由内置 Mock 生成）。"
        )
        return ScriptResult(
            synopsis=synopsis,
            shots=shots,
            model=self.model_name or "mock-v1",
            raw={"provider": self.name, "shot_count": shot_count, "style": style},
        )

    def novel_to_script(
        self,
        novel: str,
        *,
        style: str = "悬疑反转短剧",
        episode_count: int = 1,
        target_duration_sec: int = 90,
    ) -> TextResult:
        """确定性「小说 → 短剧剧本」（v1.1-2）。"""
        return mock_novel_to_script(
            novel,
            style=style,
            episode_count=episode_count,
            target_duration_sec=target_duration_sec,
            model=self.model_name or "mock-v1",
        )

    def extract_prompts(  # type: ignore[override]
        self,
        script: str,
        *,
        kind: str = "character",
        style: str = "",
    ) -> PromptExtractionResult:
        """确定性人物 / 资产提示词提炼（v1.1-2）。"""
        normalized = "asset" if kind == "asset" else "character"
        return mock_extract_prompts(
            script,
            kind=normalized,  # type: ignore[arg-type]
            style=style,
            model=self.model_name or "mock-v1",
        )


class MockImageProvider(ImageProvider):
    """生成真实 PNG 占位图并落盘。"""

    name = "mock"
    requires_api_key = False

    def __init__(self, *args, storage: StorageService | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.storage = storage or get_storage_service()

    def generate_image(
        self,
        prompt: str,
        *,
        reference_urls: Sequence[str] = (),
        width: int = 1024,
        height: int = 1024,
        negative_prompt: str | None = None,
        seed: int | None = None,
    ) -> ImageResult:
        # 受到「参考图存在」影响：有参考图时色调倾向参考图描述
        seed_text = f"{prompt}|refs={len(reference_urls)}|seed={seed}"
        data = make_png_bytes(width, height, seed_text=seed_text, label=prompt)
        relative, url = self.storage.save_bytes(
            data,
            f"mock_{abs(hash(seed_text)) % 100000}.png",
            category="mock/images",
        )
        logger.debug("Mock 生成图片 {} ({} bytes)", relative, len(data))
        return ImageResult(
            file_url=url,
            relative_path=relative,
            width=width,
            height=height,
            model=self.model_name or "mock-image-v1",
            raw={
                "provider": self.name,
                "prompt": prompt,
                "reference_count": len(reference_urls),
                "negative_prompt": negative_prompt,
                "bytes": len(data),
            },
        )


class MockAudioProvider(AudioProvider):
    """生成真实 WAV 占位音频并落盘，返回精确 duration_ms。"""

    name = "mock"
    requires_api_key = False

    def __init__(self, *args, storage: StorageService | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.storage = storage or get_storage_service()

    def synthesize(
        self,
        text: str,
        *,
        voice: str = "default",
        emotion: str = "平静",
        rate: float = 1.0,
    ) -> AudioResult:
        # 按文本长度估算语速：约 4.2 字/秒，再按 rate 缩放，45ms/字
        char_count = len(text or "")
        base_ms = max(600, int(char_count * (200 / max(rate, 0.3))))
        data = make_wav_bytes(base_ms)
        duration_ms = wav_duration_ms(data)

        relative, url = self.storage.save_bytes(
            data,
            f"mock_{abs(hash(f'{voice}:{emotion}:{text[:20]}')) % 100000}.wav",
            category="mock/audio",
        )
        logger.debug("Mock 生成音频 {} ({} ms)", relative, duration_ms)
        return AudioResult(
            file_url=url,
            relative_path=relative,
            duration_ms=duration_ms,
            sample_rate=24000,
            voice=voice,
            model=self.model_name or "mock-tts-v1",
            raw={
                "provider": self.name,
                "text_chars": char_count,
                "emotion": emotion,
                "rate": rate,
                "bytes": len(data),
            },
        )


__all__ = [
    "CAMERA_MOVES",
    "SHOT_SIZES",
    "MockAudioProvider",
    "MockImageProvider",
    "MockTextProvider",
]
