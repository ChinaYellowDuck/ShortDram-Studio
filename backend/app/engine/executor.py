"""节点执行器：把画布节点真正「跑起来」。

每个 Executor 的职责：
1. 从画布图中收集自身输入（上游节点连线的输出 / 自身 config）；
2. 调用对应类别的 Provider 产出内容；
3. 把产物写入 `NodeTake`（多版抽卡），更新节点 output / status / selected_take_id。

约定：
- Executor 不提交事务，由调用方（Job handler / Service）用 `unit_of_work` 统一提交；
- 取消检查通过 `is_cancelled` 回调注入，长耗时步骤之间调用。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.dag import EdgeSpec  # noqa: F401  —— 复用端口契约常量
from app.models import CanvasEdge, CanvasNode, NodeTake
from app.providers.base import AudioResult, ImageResult, ScriptResult, TextResult
from app.providers.registry import ProviderRegistry
from app.services.exceptions import ValidationError

#: 取消检查回调
CancelCheck = Callable[[], bool]
ProgressReport = Callable[[float, str], None]


def _noop_report(progress: float, stage: str = "") -> None:  # noqa: ARG001
    """默认进度回调（同步直跑时无需上报）。"""


def _never_cancelled() -> bool:
    return False


class NodeExecutor:
    """执行器基类。"""

    node_type: str = "base"
    media_type: str = "text"

    def __init__(self, db: Session, registry: ProviderRegistry | None = None) -> None:
        self.db = db
        self.registry = registry or ProviderRegistry(db)

    # ---------------------------------------------------------------- 图查询
    def _incoming(self, node: CanvasNode) -> list[CanvasEdge]:
        return list(
            self.db.scalars(
                select(CanvasEdge)
                .where(
                    CanvasEdge.project_id == node.project_id,
                    CanvasEdge.target_node_id == node.id,
                )
                .order_by(CanvasEdge.created_at.asc())
            ).all()
        )

    def _node(self, node_id: str) -> CanvasNode | None:
        return self.db.get(CanvasNode, node_id)

    def upstream_text(self, node: CanvasNode) -> str:
        """聚合全部文本类入边（按连线顺序拼接）。"""
        parts: list[str] = []
        for edge in self._incoming(node):
            if edge.data_type not in {"text", "script"}:
                continue
            source = self._node(edge.source_node_id)
            if source is None:
                continue
            text = self._node_text(source, edge.source_handle)
            if text:
                parts.append(text)
        return "\n".join(parts)

    def upstream_media_urls(self, node: CanvasNode, data_type: str) -> list[str]:
        """收集指定类型的上游媒体 URL（如多张参考图 / 首尾帧）。"""
        urls: list[str] = []
        for edge in self._incoming(node):
            if edge.data_type != data_type:
                continue
            source = self._node(edge.source_node_id)
            if source is None:
                continue
            url = self._selected_take_url(source)
            if url:
                urls.append(url)
        return urls

    def _node_text(self, node: CanvasNode, handle: str) -> str:
        """取上游节点要向下游传递的文本（优先采用选中 Take）。"""
        config = node.config or {}
        if node.node_type == "script" or handle in {"shots_out"}:
            script_text = self._script_text(node)
            if script_text:
                return script_text

        # 优先取选中的 Take 文本
        take_text = self._selected_take_text(node)
        if take_text:
            return take_text

        for key in ("text", "story", "prompt"):
            value = config.get(key)
            if value:
                return str(value)
        return ""

    def _script_text(self, node: CanvasNode) -> str:
        """把脚本节点的分镜列表压成可注入下游的文本。"""
        config = node.config or {}
        shots = config.get("shots")
        if not isinstance(shots, list) or not shots:
            return self._selected_take_text(node)
        lines: list[str] = []
        for shot in shots:
            if not isinstance(shot, dict):
                continue
            visual = shot.get("visual") or ""
            size = shot.get("size") or ""
            movement = shot.get("movement") or ""
            lines.append(f"镜头{shot.get('shot_no', '')} {size} {movement}：{visual}".strip())
        return "\n".join(lines)

    def _selected_take(self, node: CanvasNode) -> NodeTake | None:
        takes = list(
            self.db.scalars(
                select(NodeTake)
                .where(NodeTake.node_id == node.id)
                .order_by(NodeTake.created_at.asc())
            ).all()
        )
        if not takes:
            return None
        if node.selected_take_id:
            for take in takes:
                if take.id == node.selected_take_id:
                    return take
        return takes[-1]

    def _selected_take_text(self, node: CanvasNode) -> str:
        take = self._selected_take(node)
        return (take.content_text or "") if take else ""

    def _selected_take_url(self, node: CanvasNode) -> str | None:
        take = self._selected_take(node)
        return take.file_url if take else None

    # ---------------------------------------------------------------- Take 写入
    def add_take(
        self,
        node: CanvasNode,
        *,
        media_type: str,
        content_text: str | None = None,
        file_url: str | None = None,
        thumbnail_url: str | None = None,
        duration_ms: int | None = None,
        meta: dict[str, Any] | None = None,
        make_selected: bool = True,
    ) -> NodeTake:
        """写入新 Take，并可自动设为选中版本。"""
        if make_selected:
            # 取消旧的选中标记，保证「同一节点仅一个选中」
            for existing in self.db.scalars(
                select(NodeTake).where(NodeTake.node_id == node.id, NodeTake.is_selected.is_(True))
            ).all():
                existing.is_selected = False

        take = NodeTake(
            node_id=node.id,
            media_type=media_type,
            content_text=content_text,
            file_url=file_url,
            thumbnail_url=thumbnail_url,
            duration_ms=duration_ms,
            meta=dict(meta or {}),
            is_selected=make_selected,
        )
        self.db.add(take)
        self.db.flush()

        if make_selected:
            node.selected_take_id = take.id
        return take

    def finalize_node(self, node: CanvasNode, output: dict[str, Any]) -> None:
        """把执行结果写回节点状态。"""
        node.output = dict(output)
        node.status = "success"
        node.error_message = None
        self.db.flush()

    # ---------------------------------------------------------------- 执行入口
    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        raise NotImplementedError("子类必须实现 run()")


# ================================================================ Text


class TextExecutor(NodeExecutor):
    """文本节点：调用 LLM 扩写/改写，或直出自身文本。"""

    node_type = "text"
    media_type = "text"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}
        own_text = str(config.get("text") or config.get("prompt") or "").strip()
        upstream = self.upstream_text(node).strip()
        action = str(config.get("action") or "expand")
        max_tokens = int(config.get("max_tokens") or 1024)

        report(15, "收集上游文本")
        base_prompt = "\n".join(part for part in (upstream, own_text) if part)

        if not base_prompt:
            raise ValidationError("文本节点为空：请填写文本内容或连接上游文本节点")

        if is_cancelled():
            return {}

        report(35, "调用文本模型")
        provider = self.registry.text_provider()

        system_prompt = None
        if action == "expand":
            system_prompt = "你是专业的短剧编剧，请扩写并润色以下内容，保持画面感与节奏。"
        elif action == "rewrite":
            system_prompt = "请在不改变含义的前提下改写以下文本，使其更精炼有力。"
        elif action == "translate":
            system_prompt = "请把以下文本翻译为英文，保留影视台词的语感。"

        result: TextResult = provider.complete(
            base_prompt, system=system_prompt, max_tokens=max_tokens
        )

        if is_cancelled():
            return {}

        report(80, "写入生成结果")
        take = self.add_take(
            node,
            media_type="text",
            content_text=result.text,
            meta={
                "action": action,
                "model": result.model,
                "usage": result.usage,
                "upstream_used": bool(upstream),
            },
        )
        output = {
            "text": result.text,
            "take_id": take.id,
            "model": result.model,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


# ================================================================ Image


class ImageExecutor(NodeExecutor):
    """图片节点：聚合 prompt + 多张参考图后文生图/图生图。"""

    node_type = "image"
    media_type = "image"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}
        own_prompt = str(config.get("prompt") or "").strip()
        upstream = self.upstream_text(node).strip()

        report(15, "聚合提示词与参考图")
        prompt = "\n".join(part for part in (upstream, own_prompt) if part)
        if not prompt:
            raise ValidationError("图片节点缺少提示词：请填写 prompt 或连接上游文本节点")

        reference_urls = self.upstream_media_urls(node, "image")
        width = int(config.get("width") or 1024)
        height = int(config.get("height") or 1024)
        negative = config.get("negative_prompt")
        seed = config.get("seed")

        if is_cancelled():
            return {}

        report(40, "调用图片模型")
        provider = self.registry.image_provider()
        result: ImageResult = provider.generate_image(
            prompt,
            reference_urls=reference_urls,
            width=width,
            height=height,
            negative_prompt=str(negative) if negative else None,
            seed=int(seed) if seed is not None else None,
        )

        if is_cancelled():
            return {}

        report(85, "保存生成结果")
        take = self.add_take(
            node,
            media_type="image",
            file_url=result.file_url,
            thumbnail_url=result.thumbnail_url,
            meta={
                "prompt": prompt,
                "model": result.model,
                "width": result.width,
                "height": result.height,
                "reference_count": len(reference_urls),
                "reference_urls": reference_urls,
            },
        )
        output = {
            "image_url": result.file_url,
            "take_id": take.id,
            "width": result.width,
            "height": result.height,
            "model": result.model,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


# ================================================================ Audio


class AudioExecutor(NodeExecutor):
    """音频节点：TTS 落盘并读取精确 duration_ms。"""

    node_type = "audio"
    media_type = "audio"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}
        own_text = str(config.get("text") or "").strip()
        upstream = self.upstream_text(node).strip()

        report(15, "收集配音文本")
        # 配音语义：节点自身的台词是「本镜头要念的词」，优先级高于上游分镜文本。
        # 只有自身没写台词时才回退到上游（例如由文本节点驱动的旁白）。
        script = (own_text or upstream).strip()
        if not script:
            raise ValidationError("音频节点缺少台词：请填写文本或连接上游文本/脚本节点")

        voice = str(config.get("voice") or "default")
        emotion = str(config.get("emotion") or "平静")
        rate = float(config.get("rate") or 1.0)

        if is_cancelled():
            return {}

        report(40, "调用 TTS 引擎")
        provider = self.registry.audio_provider()
        result: AudioResult = provider.synthesize(
            script, voice=voice, emotion=emotion, rate=rate
        )

        if is_cancelled():
            return {}

        report(85, "写入音频产物")
        take = self.add_take(
            node,
            media_type="audio",
            file_url=result.file_url,
            duration_ms=result.duration_ms,
            meta={
                "text": script,
                "voice": result.voice,
                "model": result.model,
                "sample_rate": result.sample_rate,
                "emotion": emotion,
            },
        )
        output = {
            "audio_url": result.file_url,
            "take_id": take.id,
            "duration_ms": result.duration_ms,
            "voice": result.voice,
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


# ================================================================ Script


class ScriptExecutor(NodeExecutor):
    """脚本节点：LLM 输出结构化分镜列表。"""

    node_type = "script"
    media_type = "script"

    def run(
        self,
        node: CanvasNode,
        *,
        report: ProgressReport = _noop_report,
        is_cancelled: CancelCheck = _never_cancelled,
    ) -> dict[str, Any]:
        config = node.config or {}
        own_story = str(config.get("story") or config.get("text") or "").strip()
        upstream = self.upstream_text(node).strip()

        report(15, "收集故事梗概")
        story = "\n".join(part for part in (upstream, own_story) if part).strip()
        if not story:
            raise ValidationError("脚本节点缺少故事梗概：请填写文本或连接上游文本节点")

        shot_count = int(config.get("shot_count") or 4)
        style = str(config.get("style") or "悬疑反转短剧")

        if is_cancelled():
            return {}

        report(40, "调用模型拆解分镜")
        provider = self.registry.text_provider()
        result: ScriptResult = provider.script(story, shot_count=shot_count, style=style)

        if is_cancelled():
            return {}

        report(85, "写入分镜数据")
        shots_payload = [shot.to_dict() for shot in result.shots]

        # 分镜同时写入 config（供 expand-script 与前端渲染）与 Take
        new_config = dict(config)
        new_config["shots"] = shots_payload
        new_config["synopsis"] = result.synopsis
        node.config = new_config

        take = self.add_take(
            node,
            media_type="script",
            content_text=result.synopsis,
            meta={
                "shots": shots_payload,
                "model": result.model,
                "shot_count": len(shots_payload),
                "style": style,
            },
        )
        output = {
            "shots": shots_payload,
            "synopsis": result.synopsis,
            "take_id": take.id,
            "shot_count": len(shots_payload),
        }
        self.finalize_node(node, output)
        report(100, "完成")
        return output


# ================================================================ 注册表

EXECUTOR_CLASSES: dict[str, type[NodeExecutor]] = {
    TextExecutor.node_type: TextExecutor,
    ImageExecutor.node_type: ImageExecutor,
    AudioExecutor.node_type: AudioExecutor,
    ScriptExecutor.node_type: ScriptExecutor,
}


def get_executor(
    node_type: str, db: Session, registry: ProviderRegistry | None = None
) -> NodeExecutor | None:
    """按节点类型返回执行器；video/group 暂未支持（M4 补 VideoExecutor）。"""
    executor_cls = EXECUTOR_CLASSES.get(node_type)
    if executor_cls is None:
        return None
    return executor_cls(db, registry)


def supported_node_types() -> Sequence[str]:
    return tuple(EXECUTOR_CLASSES)


__all__ = [
    "AudioExecutor",
    "EXECUTOR_CLASSES",
    "ImageExecutor",
    "NodeExecutor",
    "ScriptExecutor",
    "TextExecutor",
    "get_executor",
    "supported_node_types",
]
