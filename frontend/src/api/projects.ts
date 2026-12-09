/** 项目 API。 */
import http from './http'
import type { PageResponse } from '@/types/common'
import type {
  Project,
  ProjectCreatePayload,
  ProjectListItem,
  ProjectUpdatePayload,
  Viewport,
} from '@/types/project'

export const projectsApi = {
  /** 项目列表（项目大厅卡片网格）。 */
  async list(params: { limit?: number; offset?: number } = {}): Promise<PageResponse<ProjectListItem>> {
    const { data } = await http.get<PageResponse<ProjectListItem>>('/projects', { params })
    return data
  },

  /** 新建项目。 */
  async create(payload: ProjectCreatePayload): Promise<Project> {
    const { data } = await http.post<Project>('/projects', payload)
    return data
  },

  /** 项目详情。 */
  async get(projectId: string): Promise<Project> {
    const { data } = await http.get<Project>(`/projects/${projectId}`)
    return data
  },

  /** 更新项目（重命名/描述等）。 */
  async update(projectId: string, payload: ProjectUpdatePayload): Promise<Project> {
    const { data } = await http.patch<Project>(`/projects/${projectId}`, payload)
    return data
  },

  /** 保存画布视口。 */
  async updateViewport(projectId: string, viewport: Viewport): Promise<Project> {
    const { data } = await http.put<Project>(`/projects/${projectId}/viewport`, viewport)
    return data
  },

  /** 删除项目。 */
  async remove(projectId: string): Promise<void> {
    await http.delete(`/projects/${projectId}`)
  },
}

export default projectsApi
