"""导出编排：从画布收集素材 → 调用导出服务 → 经 Job 返回下载链接。

与 M5-1 的接口约定对应：
- `collect_candidates()`：列出画布中已有视频/音频产物的节点（供前端导出抽屉）；
- `build_mp4()` / `build_draft()`：按前端选定的顺序与参数执行导出。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CanvasNode, NodeTake
from app.services.canvas_service import CanvasService
from app.services.exceptions import ValidationError
from app.services.export_service import (
    ASPECT_SIZES,
    DEFAULT_ASPECT,
    ExportAudioClip,
    ExportMp4Options,
    ExportService,
    ExportVideoClip,
    SubtitleEntry,
    auto_subtitles_from_clips,
)
from app.services.jianying_service import (
    JianyingDraftOptions,
    JianyingDraftService,
    clips_from_urls,
)
from app.services.storage_service import StorageService

#: 默认单镜头时长（无 Take 时长信息时使用）
FALLBACK_CLIP_MS = 3000


class ExportOrchestrator:
    """面向画布的导出编排。"""

    def __init__(self, db: Session, storage: StorageService | None = None) -> None:
        self.db = db
        self.canvas = CanvasService(db)
        self.export_service = ExportService(storage)
        self.draft_service = JianyingDraftService(storage)

    # ---------------------------------------------------------------- 候选素材
    def collect_candidates(self, project_id: str) -> dict[str, Any]:
        """列出画布中带产物的视频/音频节点，供前端导出抽屉展示。"""
        self.canvas.get_snapshot(project_id)  # 校验项目存在

        nodes = list(
            self.db.scalars(
                select(CanvasNode)
                .where(CanvasNode.project_id == project_id)
                .order_by(CanvasNode.created_at.asc())
            ).all()
        )

        video_items: list[dict[str, Any]] = []
        audio_items: list[dict[str, Any]] = []

        for node in nodes:
            if node.node_type not in {"video", "audio"}:
                continue
            take = self._selected_take(node)
            if take is None or not take.file_url:
                continue

            item = {
                "node_id": node.id,
                "node_type": node.node_type,
                "title": node.title or node.node_type,
                "take_id": take.id,
                "file_url": take.file_url,
                "thumbnail_url": take.thumbnail_url,
                "duration_ms": take.duration_ms or FALLBACK_CLIP_MS,
                "status": node.status,
                "meta": {
                    "aspect_ratio": (take.meta or {}).get("aspect_ratio"),
                    "camera": (take.meta or {}).get("camera"),
                    "voice": (take.meta or {}).get("voice"),
                },
            }
            if node.node_type == "video":
                video_items.append(item)
            else:
                audio_items.append(item)

        return {
            "project_id": project_id,
            "videos": video_items,
            "audios": audio_items,
            "video_count": len(video_items),
            "audio_count": len(audio_items),
            "aspect_options": list(ASPECT_SIZES),
        }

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

    # ---------------------------------------------------------------- 素材解析
    def _resolve_clips(
        self, project_id: str, node_ids: list[str], *, expected_type: str
    ) -> list[dict[str, Any]]:
        """按给定节点顺序解析出素材信息（顺序即时间线顺序）。"""
        resolved: list[dict[str, Any]] = []
        for node_id in node_ids:
            node = self.canvas.get_node(project_id, node_id)
            if node.node_type != expected_type:
                raise ValidationError(
                    f"节点「{node.title}」类型为 {node.node_type}，不能放入 {expected_type} 轨道",
                    details={"node_id": node_id},
                )
            take = self._selected_take(node)
            if take is None or not take.file_url:
                raise ValidationError(
                    f"节点「{node.title}」还没有生成产物，请先运行该节点",
                    details={"node_id": node_id},
                )
            resolved.append(
                {
                    "file_url": take.file_url,
                    "label": node.title or node.node_type,
                    "duration_ms": take.duration_ms or FALLBACK_CLIP_MS,
                }
            )
        return resolved

    # ---------------------------------------------------------------- MP4
    def build_mp4(
        self,
        project_id: str,
        *,
        video_node_ids: list[str],
        audio_node_ids: list[str] | None = None,
        aspect_ratio: str = DEFAULT_ASPECT,
        burn_subtitles: bool = True,
        subtitles: list[dict[str, Any]] | None = None,
        filename: str = "shortdram_export.mp4",
    ) -> dict[str, Any]:
        """按选定顺序导出成片 MP4。"""
        if not video_node_ids:
            raise ValidationError("请至少选择一个视频节点")

        videos = self._resolve_clips(project_id, video_node_ids, expected_type="video")
        audios = self._resolve_clips(
            project_id, audio_node_ids or [], expected_type="audio"
        )

        video_clips = [ExportVideoClip(file_url=v["file_url"], label=v["label"]) for v in videos]
        audio_clips = [ExportAudioClip(file_url=a["file_url"], label=a["label"]) for a in audios]

        # 字幕：显式传入优先，否则按片段自动生成
        subtitle_entries: list[SubtitleEntry] = []
        if subtitles:
            subtitle_entries = [
                SubtitleEntry(
                    text=str(item.get("text") or ""),
                    start_ms=int(item.get("start_ms") or 0),
                    end_ms=int(item.get("end_ms") or 0),
                )
                for item in subtitles
                if str(item.get("text") or "").strip()
            ]
        elif burn_subtitles:
            subtitle_entries = auto_subtitles_from_clips(
                video_clips, [v["duration_ms"] for v in videos]
            )

        options = ExportMp4Options(
            aspect_ratio=aspect_ratio, burn_subtitles=burn_subtitles
        )
        result = self.export_service.export_mp4(
            video_clips, audio_clips, subtitle_entries, options, filename=filename
        )
        result["timeline"] = [
            {
                "node_id": node_id,
                "title": video["label"],
                "file_url": video["file_url"],
                "duration_ms": video["duration_ms"],
            }
            for node_id, video in zip(video_node_ids, videos, strict=False)
        ]
        result["audio_timeline"] = [
            {"node_id": node_id, "title": audio["label"], "file_url": audio["file_url"]}
            for node_id, audio in zip(audio_node_ids or [], audios, strict=False)
        ]
        return result

    # ---------------------------------------------------------------- 剪映草稿
    def build_draft(
        self,
        project_id: str,
        *,
        video_node_ids: list[str],
        audio_node_ids: list[str] | None = None,
        aspect_ratio: str = DEFAULT_ASPECT,
        draft_name: str = "ShortDram 草稿",
        burn_subtitles: bool = True,
        filename: str = "shortdram_draft.zip",
    ) -> dict[str, Any]:
        """按选定顺序导出剪映草稿 ZIP。"""
        if not video_node_ids and not (audio_node_ids or []):
            raise ValidationError("请至少选择一个视频或音频节点")

        videos = self._resolve_clips(project_id, video_node_ids, expected_type="video")
        audios = self._resolve_clips(
            project_id, audio_node_ids or [], expected_type="audio"
        )

        video_clips = clips_from_urls(
            [(v["file_url"], v["label"], v["duration_ms"]) for v in videos]
        )
        audio_clips = clips_from_urls(
            [(a["file_url"], a["label"], a["duration_ms"]) for a in audios]
        )

        subtitles: list[SubtitleEntry] = []
        if burn_subtitles and videos:
            subtitles = auto_subtitles_from_clips(
                [ExportVideoClip(file_url=v["file_url"], label=v["label"]) for v in videos],
                [v["duration_ms"] for v in videos],
            )

        options = JianyingDraftOptions(
            draft_name=draft_name,
            aspect_ratio=aspect_ratio,
            video_clips=video_clips,
            audio_clips=audio_clips,
            subtitles=subtitles,
        )
        return self.draft_service.export_draft(options, filename=filename)


__all__ = ["ExportOrchestrator", "FALLBACK_CLIP_MS"]
