"""Mock 供应商的小说改编与提示词提炼（v1.1-2）。

确定性、离线可测：不依赖网络与随机，同输入同输出，便于断言。
从 `mock.py` 抽出的原因：保持 `mock.py` 单文件 ≤400 行。
"""

from __future__ import annotations

import re
from typing import Literal

from app.providers.base import PromptAssetSpec, PromptExtractionResult, TextResult

#: 常见中文人名/角色线索词（用于从小说中抽取人物候选）
_ROLE_HINTS = (
    "女主",
    "男主",
    "女主",
    "少年",
    "少女",
    "老人",
    "先生",
    "小姐",
    "律师",
    "医生",
    "警察",
    "侦探",
    "老板",
    "助理",
    "母亲",
    "父亲",
    "哥哥",
    "姐姐",
)

#: 场景线索词
_SCENE_WORDS = (
    "天台",
    "走廊",
    "街道",
    "办公室",
    "咖啡馆",
    "图书馆",
    "地下室",
    "楼梯间",
    "客厅",
    "卧室",
    "医院",
    "教室",
    "车站",
    "巷子",
    "庄园",
    "码头",
)

#: 道具线索词
_PROP_WORDS = (
    "怀表",
    "手机",
    "照片",
    "信件",
    "日记",
    "钥匙",
    "戒指",
    "项链",
    "手电",
    "录音笔",
    "相机",
    "匕首",
    "药瓶",
    "地图",
)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _first_sentences(text: str, limit: int = 3) -> list[str]:
    """按中文句末标点切出前若干句（用于确定性生成剧本骨架）。"""
    parts = [seg.strip() for seg in re.split(r"[。！？\n]", text or "") if seg.strip()]
    return parts[:limit]


def _extract_names(text: str) -> list[str]:
    """极简确定性命名抽取：优先显式「角色：姓名」格式，其次线索词。"""
    names: list[str] = []
    # 形如「林夏：」「顾言：」的对白前缀视为人物
    for match in re.finditer(
        r"(?:^|[\n。！？；，、])\s*([\u4e00-\u9fa5]{2,4})\s*[：:]", text or ""
    ):
        name = match.group(1).strip()
        if name and name not in names and not name.endswith(("场", "幕")):
            names.append(name)
    # 句首「人名 + 常见动作」也视为人物（如「林夏推开门」）
    for match in re.finditer(
        r"(?:^|[\n。！？])\s*([\u4e00-\u9fa5]{2,3})(?:推开|走进|看着|说道|抬头|转身|站在)",
        text or "",
    ):
        name = match.group(1).strip()
        if name and name not in names and not name.endswith(("场", "幕")):
            names.append(name)
    if names:
        return names[:8]
    # 退回到线索词构造
    for hint in _ROLE_HINTS:
        if hint in (text or ""):
            names.append(f"{hint}角色")
        if len(names) >= 6:
            break
    return names or ["主角"]


def _extract_scenes(text: str) -> list[str]:
    found = [word for word in _SCENE_WORDS if word in (text or "")]
    return found[:6] or ["深夜街头"]


def _extract_props(text: str) -> list[str]:
    found = [word for word in _PROP_WORDS if word in (text or "")]
    return found[:6]


def mock_novel_to_script(
    novel: str,
    *,
    style: str = "悬疑反转短剧",
    episode_count: int = 1,
    target_duration_sec: int = 90,
    model: str = "mock-v1",
) -> TextResult:
    """确定性「小说 → 短剧剧本」：输出带场次头、人物、动作、对白与反转标记的文本。"""
    clean = _clean(novel) or "一个悬疑反转的短剧开场"
    names = _extract_names(clean)
    scenes = _extract_scenes(clean)
    sentences = _first_sentences(clean, limit=4) or [clean[:40]]
    shot_count = max(3, min(12, round(target_duration_sec / 15) or 4))
    episodes = max(1, int(episode_count))

    lines: list[str] = [
        f"【剧名】{style[:12]}·{sentences[0][:12]}",
        f"【共 {episodes} 集｜单集约 {target_duration_sec} 秒｜风格：{style}】",
        "",
    ]
    per_episode = max(1, shot_count // episodes)
    seq = 0
    for ep in range(episodes):
        lines.append(f"== 第 {ep + 1} 集 ==")
        for index in range(per_episode):
            seq += 1
            scene = scenes[index % len(scenes)]
            speaker = names[index % len(names)]
            action = sentences[index % len(sentences)]
            lines.append(
                f"第{seq}场 | 场景：{scene} | 时间：{'夜' if index % 2 else '日'} | "
                f"人物：{'、'.join(names)}"
            )
            lines.append(f"△ {action}。")
            lines.append(f"{speaker}：这一切，早有预兆。")
            lines.append("【情绪】紧张压抑")
        lines.append("【反转】真相在最后一刻被推翻。")
        lines.append("【卡点】下一集将揭晓关键线索。")
        lines.append("")

    body = "\n".join(lines).strip()
    return TextResult(
        text=body,
        model=model,
        usage={"prompt_chars": len(novel or ""), "completion_chars": len(body)},
        raw={
            "provider": "mock",
            "style": style,
            "episode_count": episodes,
            "target_duration_sec": target_duration_sec,
            "mock": True,
        },
    )


def mock_extract_prompts(
    script: str,
    *,
    kind: Literal["character", "asset"],
    style: str = "",
    model: str = "mock-v1",
) -> PromptExtractionResult:
    """确定性提炼人物 / 资产提示词条目。"""
    clean = _clean(script)
    name_pool = _extract_names(clean)
    items: list[PromptAssetSpec] = []

    if kind == "character":
        for index, name in enumerate(name_pool[:6]):
            role = "主角" if index == 0 else ("反派" if index == 1 else "配角")
            items.append(
                PromptAssetSpec(
                    name=name,
                    asset_type="character",
                    description=f"{role}，在{style or '悬疑短剧'}中推动剧情。",
                    visual_anchor=f"{name}：{role}气质，服装配色统一，面部特征清晰可辨",
                    prompt=(
                        f"{name} 角色三视图定妆照，{style or '悬疑短剧'}风格，"
                        "正面/侧面/背面全身，统一光线与比例，干净背景"
                    ),
                    tags=[role, "定妆", "三视图"],
                )
            )
    else:
        scenes = _extract_scenes(clean)
        props = _extract_props(clean)
        for name in scenes[:4]:
            items.append(
                PromptAssetSpec(
                    name=name,
                    asset_type="scene",
                    description=f"{name}，短剧中的主要场景。",
                    visual_anchor=f"{name}：空间结构与光影氛围保持统一",
                    prompt=f"{name} 场景概念图，{style or '悬疑短剧'}氛围，广角建立镜头，色彩统一",
                    tags=["场景", "概念图"],
                )
            )
        for name in props[:4]:
            items.append(
                PromptAssetSpec(
                    name=name,
                    asset_type="prop",
                    description=f"{name}，推动剧情的关键道具。",
                    visual_anchor=f"{name}：材质与磨损细节固定一致",
                    prompt=f"{name} 道具特写概念图，材质细节清晰，纯色背景",
                    tags=["道具", "特写"],
                )
            )
        if not items:
            items.append(
                PromptAssetSpec(
                    name="主场景",
                    asset_type="scene",
                    description="未识别到明确场景，使用默认主场景。",
                    visual_anchor="主场景：空间结构统一，光影克制",
                    prompt="主场景概念图，广角建立镜头",
                    tags=["场景"],
                )
            )

    label = "人物" if kind == "character" else "场景/道具"
    lines = [f"共提炼 {len(items)} 个{label}："]
    for index, item in enumerate(items, start=1):
        lines.append(f"{index}. {item.name}（{item.visual_anchor}）")
    return PromptExtractionResult(
        items=items,
        summary="\n".join(lines),
        model=model,
        raw={"provider": "mock", "kind": kind, "mock": True},
    )


def mock_shot_narrative(
    text: str, *, index: int, shot_count: int
) -> tuple[list[str], str]:
    """给 Mock 拆镜补上 characters 与 scene（确定性）。"""
    names = _extract_names(text)
    scenes = _extract_scenes(text)
    chars = names[:2] if names else []
    scene = scenes[index % len(scenes)] if scenes else ""
    return chars, scene


__all__ = [
    "mock_extract_prompts",
    "mock_novel_to_script",
    "mock_shot_narrative",
]
