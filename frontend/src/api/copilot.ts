/** AI 导演（Copilot）API。 */
import http from './http'
import type {
  CopilotChatPayload,
  CopilotChatResponse,
  CopilotSkillSchema,
} from '@/types/copilot'

const base = (projectId: string) => `/projects/${projectId}/copilot`

export const copilotApi = {
  /** 可用 Skill 目录（外部 Agent 也可直接发现）。 */
  async skills(projectId: string): Promise<CopilotSkillSchema[]> {
    const { data } = await http.get<{ skills: CopilotSkillSchema[] }>(
      `${base(projectId)}/skills`,
    )
    return data.skills
  },

  /** 读取画布快照（inspect_board）。 */
  async board(projectId: string): Promise<Record<string, unknown>> {
    const { data } = await http.get<Record<string, unknown>>(`${base(projectId)}/board`)
    return data
  },

  /** 自然语言 → 画布操作。 */
  async chat(projectId: string, payload: CopilotChatPayload): Promise<CopilotChatResponse> {
    const { data } = await http.post<CopilotChatResponse>(`${base(projectId)}/chat`, payload)
    return data
  },
}

export default copilotApi
