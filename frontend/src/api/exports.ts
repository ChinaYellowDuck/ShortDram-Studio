/** 成片导出 API。 */
import http from './http'
import type {
  ExportCandidatesResponse,
  ExportJianyingPayload,
  ExportJianyingResult,
  ExportMp4Payload,
  ExportMp4Result,
} from '@/types/export'
import type { JobCreateResponse } from '@/types/job'

const base = (projectId: string) => `/projects/${projectId}/exports`

export const exportsApi = {
  /** 列出画布中可导出的视频/音频素材。 */
  async candidates(projectId: string): Promise<ExportCandidatesResponse> {
    const { data } = await http.get<ExportCandidatesResponse>(`${base(projectId)}/candidates`)
    return data
  },

  /** 异步导出 MP4，返回 Job（前端轮询进度）。 */
  async exportMp4(projectId: string, payload: ExportMp4Payload): Promise<JobCreateResponse> {
    const { data } = await http.post<JobCreateResponse>(`${base(projectId)}/mp4`, payload)
    return data
  },

  /** 同步导出 MP4（调试/小素材时使用）。 */
  async exportMp4Sync(projectId: string, payload: ExportMp4Payload): Promise<ExportMp4Result> {
    const { data } = await http.post<ExportMp4Result>(`${base(projectId)}/mp4/sync`, payload, {
      timeout: 10 * 60 * 1000,
    })
    return data
  },

  /** 导出剪映草稿 ZIP。 */
  async exportJianying(
    projectId: string,
    payload: ExportJianyingPayload,
  ): Promise<ExportJianyingResult> {
    const { data } = await http.post<ExportJianyingResult>(
      `${base(projectId)}/jianying`,
      payload,
      { timeout: 10 * 60 * 1000 },
    )
    return data
  },
}

export default exportsApi
