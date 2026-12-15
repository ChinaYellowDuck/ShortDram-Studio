/** Job 领域类型（与后端 schemas/job.py 对应）。 */

export type JobStatus = 'pending' | 'running' | 'success' | 'failed' | 'cancelled'

export type JobType = 'node_run' | 'node_run_downstream' | 'expand_script' | 'expand_prompts'

export interface Job {
  id: string
  project_id: string
  node_id: string | null
  job_type: string
  status: JobStatus
  progress: number
  error_message: string | null
  payload: Record<string, unknown>
  result: Record<string, unknown>
  started_at: string | null
  finished_at: string | null
  created_at: string
}

export interface JobCreateResponse extends Job {
  poll_url: string
}

export interface NodeRunOptions {
  wait?: boolean
}

export interface RunDownstreamOptions {
  include_self?: boolean
  wait?: boolean
}

export interface ExpandScriptOptions {
  create_video?: boolean
  create_audio?: boolean
  title_prefix?: string
}

export interface ExpandPromptsOptions {
  /** 同时创建资产库草稿（v1.1-2） */
  register_assets?: boolean
}

export const TERMINAL_JOB_STATUSES: JobStatus[] = ['success', 'failed', 'cancelled']

export const JOB_STATUS_LABELS: Record<JobStatus, string> = {
  pending: '排队中',
  running: '运行中',
  success: '已完成',
  failed: '失败',
  cancelled: '已取消',
}

export function isTerminal(status: JobStatus): boolean {
  return TERMINAL_JOB_STATUSES.includes(status)
}
