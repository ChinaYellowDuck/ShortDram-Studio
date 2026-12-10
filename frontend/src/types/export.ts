/** 导出相关类型（与后端 schemas/export.py 对应）。 */

export type ExportAspect = '9:16' | '16:9' | '1:1'

export type ExportFormat = 'mp4' | 'jianying'

export interface ExportCandidate {
  node_id: string
  node_type: string
  title: string
  take_id: string
  file_url: string
  thumbnail_url: string | null
  duration_ms: number
  status: string
  meta: Record<string, unknown>
}

export interface ExportCandidatesResponse {
  project_id: string
  videos: ExportCandidate[]
  audios: ExportCandidate[]
  video_count: number
  audio_count: number
  aspect_options: string[]
}

export interface SubtitleInput {
  text: string
  start_ms: number
  end_ms: number
}

export interface ExportMp4Payload {
  aspect_ratio: ExportAspect
  video_node_ids: string[]
  audio_node_ids?: string[]
  burn_subtitles?: boolean
  subtitles?: SubtitleInput[] | null
  filename?: string
}

export interface TimelineItem {
  node_id: string
  title: string
  file_url: string
  duration_ms: number
}

export interface ExportMp4Result {
  file_url: string
  relative_path: string
  size_bytes: number
  width: number
  height: number
  aspect_ratio: string
  clip_count: number
  audio_count: number
  subtitle_count: number
  has_subtitles: boolean
  timeline: TimelineItem[]
  audio_timeline: Record<string, unknown>[]
}

export interface ExportJianyingPayload {
  aspect_ratio: ExportAspect
  video_node_ids: string[]
  audio_node_ids?: string[]
  burn_subtitles?: boolean
  draft_name?: string
  filename?: string
}

export interface ExportJianyingResult {
  file_url: string
  relative_path: string
  size_bytes: number
  draft_id: string
  draft_name: string
  aspect_ratio: string
  video_count: number
  audio_count: number
  subtitle_count: number
  entry_files: string[]
}

/** 导出抽屉内的可排序轨道项（在候选素材基础上加本地排序键）。 */
export interface TrackItem extends ExportCandidate {
  /** 唯一键：node_id + take_id，允许同一节点多版本 */
  trackKey: string
}

export const ASPECT_LABELS: Record<ExportAspect, string> = {
  '9:16': '9:16 竖屏',
  '16:9': '16:9 横屏',
  '1:1': '1:1 方形',
}

export function trackKeyOf(candidate: ExportCandidate): string {
  return `${candidate.node_id}:${candidate.take_id}`
}

export function formatDuration(ms: number): string {
  const totalSeconds = Math.max(0, Math.round(ms / 1000))
  const mm = String(Math.floor(totalSeconds / 60)).padStart(2, '0')
  const ss = String(totalSeconds % 60).padStart(2, '0')
  return `${mm}:${ss}`
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}
