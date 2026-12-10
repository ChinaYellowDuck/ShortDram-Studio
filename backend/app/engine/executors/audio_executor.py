"""AudioExecutor：音频节点执行器（TTS 落盘并回读精确时长）。"""

from __future__ import annotations

from typing import Any

from app.engine.executor import (
    CancelCheck,
    NodeExecutor,
    ProgressReport,
    _never_cancelled,
    _noop_report,
)
from app.models import CanvasNode
from app.providers.base import AudioResult
from app.services.exceptions import ValidationError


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


__all__ = ["AudioExecutor"]
