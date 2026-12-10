"""导出 Schema。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

AspectLiteral = Literal["9:16", "16:9", "1:1"]
ExportFormatLiteral = Literal["mp4", "jianying"]


class ExportCandidate(BaseModel):
    """导出抽屉里的一个候选素材节点。"""

    node_id: str
    node_type: str
    title: str
    take_id: str
    file_url: str
    thumbnail_url: str | None = None
    duration_ms: int = 0
    status: str = "idle"
    meta: dict[str, Any] = Field(default_factory=dict)


class ExportCandidatesResponse(BaseModel):
    """可导出素材清单。"""

    project_id: str
    videos: list[ExportCandidate] = Field(default_factory=list)
    audios: list[ExportCandidate] = Field(default_factory=list)
    video_count: int = 0
    audio_count: int = 0
    aspect_options: list[str] = Field(default_factory=list)


class SubtitleInput(BaseModel):
    """字幕条目（毫秒）。"""

    text: str = Field(min_length=1, max_length=500)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)

    @field_validator("end_ms")
    @classmethod
    def _end_after_start(cls, value: int, info) -> int:  # noqa: ANN001
        start = (info.data or {}).get("start_ms", 0)
        if value <= start:
            raise ValueError("字幕结束时间必须大于开始时间")
        return value


class ExportMp4Request(BaseModel):
    """MP4 导出请求。"""

    format: ExportFormatLiteral = "mp4"
    aspect_ratio: AspectLiteral = "9:16"
    video_node_ids: list[str] = Field(min_length=1, description="按时间线顺序")
    audio_node_ids: list[str] = Field(default_factory=list)
    burn_subtitles: bool = True
    subtitles: list[SubtitleInput] | None = Field(
        default=None, description="不传则按片段时长自动铺排"
    )
    filename: str = Field(default="shortdram_export.mp4", max_length=120)


class ExportJianyingRequest(BaseModel):
    """剪映草稿导出请求。"""

    format: ExportFormatLiteral = "jianying"
    aspect_ratio: AspectLiteral = "9:16"
    video_node_ids: list[str] = Field(default_factory=list)
    audio_node_ids: list[str] = Field(default_factory=list)
    burn_subtitles: bool = True
    draft_name: str = Field(default="ShortDram 草稿", max_length=120)
    filename: str = Field(default="shortdram_draft.zip", max_length=120)


class ExportResult(BaseModel):
    """导出产物。"""

    file_url: str
    relative_path: str
    size_bytes: int
    format: str = "mp4"


class ExportMp4Result(ExportResult):
    """MP4 导出结果。"""

    width: int = 0
    height: int = 0
    aspect_ratio: str = "9:16"
    clip_count: int = 0
    audio_count: int = 0
    subtitle_count: int = 0
    has_subtitles: bool = False
    timeline: list[dict[str, Any]] = Field(default_factory=list)
    audio_timeline: list[dict[str, Any]] = Field(default_factory=list)


class ExportJianyingResult(ExportResult):
    """剪映草稿导出结果。"""

    draft_id: str = ""
    draft_name: str = ""
    aspect_ratio: str = "9:16"
    video_count: int = 0
    audio_count: int = 0
    subtitle_count: int = 0
    entry_files: list[str] = Field(default_factory=list)
