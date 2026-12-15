/** 节点执行与 Job 轮询 API。 */
import http from './http'
import type { PageResponse } from '@/types/common'
import type {
  ExpandPromptsOptions,
  ExpandScriptOptions,
  Job,
  JobCreateResponse,
  NodeRunOptions,
  RunDownstreamOptions,
} from '@/types/job'

const projectBase = (projectId: string) => `/projects/${projectId}/nodes`

export const nodeRunApi = {
  /** 运行单个节点（默认异步，返回 job）。 */
  async run(
    projectId: string,
    nodeId: string,
    options: NodeRunOptions = {},
  ): Promise<JobCreateResponse> {
    const { data } = await http.post<JobCreateResponse>(
      `${projectBase(projectId)}/${nodeId}/run`,
      { wait: options.wait ?? false },
    )
    return data
  },

  /** 从该节点按拓扑序局部重算下游。 */
  async runDownstream(
    projectId: string,
    nodeId: string,
    options: RunDownstreamOptions = {},
  ): Promise<JobCreateResponse> {
    const { data } = await http.post<JobCreateResponse>(
      `${projectBase(projectId)}/${nodeId}/run-downstream`,
      { include_self: options.include_self ?? true, wait: options.wait ?? false },
    )
    return data
  },

  /** 把脚本节点的分镜一键铺成下游 Image + Video + Audio。 */
  async expandScript(
    projectId: string,
    nodeId: string,
    options: ExpandScriptOptions = {},
  ): Promise<JobCreateResponse> {
    const { data } = await http.post<JobCreateResponse>(
      `${projectBase(projectId)}/${nodeId}/expand-script`,
      {
        create_video: options.create_video ?? true,
        create_audio: options.create_audio ?? true,
        title_prefix: options.title_prefix ?? '镜头',
      },
    )
    return data
  },

  /** 把文本节点提炼的人物/资产提示词铺成 Image 节点（v1.1-2）。 */
  async expandPrompts(
    projectId: string,
    nodeId: string,
    options: ExpandPromptsOptions = {},
  ): Promise<JobCreateResponse> {
    const { data } = await http.post<JobCreateResponse>(
      `/projects/${projectId}/canvas/nodes/${nodeId}/expand-prompts`,
      { register_assets: options.register_assets ?? false },
    )
    return data
  },
}

export const jobsApi = {
  /** 查询单个任务状态（轮询入口）。 */
  async get(jobId: string): Promise<Job> {
    const { data } = await http.get<Job>(`/jobs/${jobId}`)
    return data
  },

  /** 任务列表。 */
  async list(params: {
    project_id?: string
    node_id?: string
    status?: string
    limit?: number
    offset?: number
  } = {}): Promise<PageResponse<Job>> {
    const { data } = await http.get<PageResponse<Job>>('/jobs', { params })
    return data
  },

  /** 取消任务。 */
  async cancel(jobId: string): Promise<Job> {
    const { data } = await http.post<Job>(`/jobs/${jobId}/cancel`)
    return data
  },
}

export default nodeRunApi
