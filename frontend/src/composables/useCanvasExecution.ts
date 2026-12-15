/**
 * 画布执行动作（M3）：运行节点 / 局部重算 / 脚本展开 / 切换 Take。
 *
 * 从 `stores/canvas.ts` 抽出，避免 store 文件超过 400 行规范上限。
 * 这些函数接收 store 实例作为参数，不直接依赖 Pinia 的内部结构。
 */
import { nodeRunApi } from '@/api/nodeRun'
import type { CanvasNode, NodeStatus } from '@/types/canvas'
import type { JobCreateResponse } from '@/types/job'

/** store 需要提供的最小能力（结构化类型，避免循环 import）。 */
export interface ExecutionHost {
  projectId: string | null
  nodes: CanvasNode[]
  setNodeStatus: (nodeId: string, status: NodeStatus) => void
  applyNodes: (nodes: CanvasNode[]) => void
  refreshCanvas: () => Promise<void>
  updateNode: (
    nodeId: string,
    changes: Partial<CanvasNode>,
    options?: { record?: boolean },
  ) => Promise<void>
}

/** 运行单个节点，返回 Job（前端凭 job.id 轮询）。 */
export async function runNodeAction(
  host: ExecutionHost,
  nodeId: string,
): Promise<JobCreateResponse | null> {
  if (!host.projectId) return null
  host.setNodeStatus(nodeId, 'running')
  try {
    return await nodeRunApi.run(host.projectId, nodeId)
  } catch {
    host.setNodeStatus(nodeId, 'error')
    return null
  }
}

/** 从指定节点起局部重算下游。 */
export async function runDownstreamAction(
  host: ExecutionHost,
  nodeId: string,
  includeSelf = true,
): Promise<JobCreateResponse | null> {
  if (!host.projectId) return null
  try {
    return await nodeRunApi.runDownstream(host.projectId, nodeId, {
      include_self: includeSelf,
    })
  } catch {
    return null
  }
}

/** 脚本分镜一键铺到画布（完成后立即刷新节点列表）。 */
export async function expandScriptAction(
  host: ExecutionHost,
  nodeId: string,
  options: { create_video?: boolean; create_audio?: boolean; title_prefix?: string } = {},
): Promise<JobCreateResponse | null> {
  if (!host.projectId) return null
  try {
    const job = await nodeRunApi.expandScript(host.projectId, nodeId, options)
    await host.refreshCanvas()
    return job
  } catch {
    return null
  }
}

/** 把文本节点提炼的人物/资产提示词铺成生图节点（v1.1-2）。 */
export async function expandPromptsAction(
  host: ExecutionHost,
  nodeId: string,
  options: { register_assets?: boolean } = {},
): Promise<JobCreateResponse | null> {
  if (!host.projectId) return null
  try {
    const job = await nodeRunApi.expandPrompts(host.projectId, nodeId, options)
    await host.refreshCanvas()
    return job
  } catch {
    return null
  }
}

/** 把某个 Take 设为节点选中版本。 */
export async function selectTakeAction(
  host: ExecutionHost,
  nodeId: string,
  takeId: string,
): Promise<void> {
  await host.updateNode(nodeId, { selected_take_id: takeId }, { record: false })
}
