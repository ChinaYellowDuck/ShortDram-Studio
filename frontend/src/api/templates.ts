/** 工作流模板 API。 */
import http from './http'
import type {
  TemplateApplyPayload,
  TemplateApplyResponse,
  TemplateCreatePayload,
  TemplateInstantiatePayload,
  TemplateInstantiateResponse,
  TemplateSummary,
  WorkflowTemplate,
} from '@/types/template'

export const templatesApi = {
  /** 模板列表（含内置模板）。 */
  async list(params: { category?: string; keyword?: string } = {}): Promise<TemplateSummary[]> {
    const { data } = await http.get<TemplateSummary[]>('/templates', { params })
    return data
  },

  /** 模板详情（含图快照）。 */
  async get(templateId: string): Promise<WorkflowTemplate> {
    const { data } = await http.get<WorkflowTemplate>(`/templates/${templateId}`)
    return data
  },

  /** 从画布 / 分组 / 指定节点保存为模板。 */
  async saveFromProject(
    projectId: string,
    payload: TemplateCreatePayload,
  ): Promise<WorkflowTemplate> {
    const { data } = await http.post<WorkflowTemplate>(
      `/templates/from-project/${projectId}`,
      payload,
    )
    return data
  },

  /** 把模板应用到当前画布。 */
  async apply(
    templateId: string,
    projectId: string,
    payload: TemplateApplyPayload = {},
  ): Promise<TemplateApplyResponse> {
    const { data } = await http.post<TemplateApplyResponse>(
      `/templates/${templateId}/apply/${projectId}`,
      payload,
    )
    return data
  },

  /** 用模板新建项目。 */
  async instantiate(
    templateId: string,
    payload: TemplateInstantiatePayload = {},
  ): Promise<TemplateInstantiateResponse> {
    const { data } = await http.post<TemplateInstantiateResponse>(
      `/templates/${templateId}/instantiate`,
      payload,
    )
    return data
  },

  /** 删除自定义模板。 */
  async remove(templateId: string): Promise<void> {
    await http.delete(`/templates/${templateId}`)
  },
}

export default templatesApi
