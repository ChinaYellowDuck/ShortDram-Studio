/** Copilot（AI 导演）类型。 */

export interface CopilotSkillCall {
  skill: string
  arguments: Record<string, unknown>
}

export interface CopilotPlan {
  summary: string
  skills: CopilotSkillCall[]
}

export interface CopilotSkillSchema {
  name: string
  description: string
  parameters: Record<string, unknown>
}

export interface CopilotChatPayload {
  instruction: string
  dry_run?: boolean
}

export interface CopilotChatResponse {
  summary: string
  executed: {
    step: number
    skill: string
    result: Record<string, unknown>
  }[]
  errors: Record<string, unknown>[]
  node_count: number
  edge_count: number
  created_node_ids: string[]
  plan: CopilotPlan | null
  dry_run: boolean
}

/** 对话历史条目（前端展示用）。 */
export interface CopilotMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  createdAt: string
  /** 助手消息附带的执行统计 */
  stats?: {
    nodeCount: number
    edgeCount: number
    created: number
    errorCount: number
  }
}
