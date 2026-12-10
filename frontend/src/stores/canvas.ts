/**
 * 画布状态管理（M2 核心 + M3 节点执行）。
 *
 * 职责：
 * - 持有 nodes / edges / 选中态 / 视口；
 * - 把 Vue Flow 的交互（拖拽、连线、删除）翻译为后端 API 调用；
 * - 撤销/重做栈 + 防抖持久化（坐标批量移动合并成一次请求）；
 * - M3：触发节点运行并刷新产物（Takes）。
 *
 * 约定：本地先改（乐观更新），请求失败由调用方回滚并提示。
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import canvasApi, { type NodePosition } from '@/api/canvas'
import { nodeRunApi } from '@/api/nodeRun'
import { useDebouncedTask } from '@/composables/useDebouncedTask'
import { useUndoRedo } from '@/composables/useUndoRedo'
import type {
  CanvasEdge,
  CanvasNode,
  CanvasSnapshot,
  NodeStatus,
  NodeType,
} from '@/types/canvas'
import type { JobCreateResponse } from '@/types/job'
import type { Viewport } from '@/types/project'

export interface CanvasGraphState {
  nodes: CanvasNode[]
  edges: CanvasEdge[]
}

const DEFAULT_VIEWPORT: Viewport = { x: 0, y: 0, zoom: 1 }

function cloneGraph(state: CanvasGraphState): CanvasGraphState {
  return {
    nodes: state.nodes.map((node) => ({ ...node, config: { ...node.config } })),
    edges: state.edges.map((edge) => ({ ...edge })),
  }
}

export const useCanvasStore = defineStore('canvas', () => {
  // ---------------------------------------------------------------- 状态
  const projectId = ref<string | null>(null)
  const projectName = ref('')
  const nodes = ref<CanvasNode[]>([])
  const edges = ref<CanvasEdge[]>([])
  const viewport = ref<Viewport>({ ...DEFAULT_VIEWPORT })
  const selectedNodeIds = ref<string[]>([])
  const selectedEdgeIds = ref<string[]>([])
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<string | null>(null)

  // ---------------------------------------------------------------- 历史
  const history = useUndoRedo<CanvasGraphState>(60)
  const canUndo = history.canUndo
  const canRedo = history.canRedo

  const currentNode = computed<CanvasNode | null>(() => {
    if (selectedNodeIds.value.length !== 1) return null
    return nodes.value.find((node) => node.id === selectedNodeIds.value[0]) ?? null
  })

  const nodeMap = computed(() => {
    const map = new Map<string, CanvasNode>()
    for (const node of nodes.value) map.set(node.id, node)
    return map
  })

  const staleCount = computed(() => nodes.value.filter((n) => n.status === 'stale').length)

  function snapshot(): CanvasGraphState {
    return cloneGraph({ nodes: nodes.value, edges: edges.value })
  }

  function applyGraph(state: CanvasGraphState) {
    nodes.value = state.nodes
    edges.value = state.edges
    // 撤销后选中项可能已不存在
    const ids = new Set(nodes.value.map((node) => node.id))
    selectedNodeIds.value = selectedNodeIds.value.filter((id) => ids.has(id))
  }

  /** 在修改前记录历史。 */
  function record(label: string) {
    history.push(snapshot(), label)
  }

  // ---------------------------------------------------------------- 读取
  async function loadCanvas(id: string) {
    loading.value = true
    error.value = null
    try {
      const data: CanvasSnapshot = await canvasApi.getCanvas(id)
      projectId.value = data.project_id
      projectName.value = data.project_name
      nodes.value = data.nodes
      edges.value = data.edges
      const v = data.viewport ?? {}
      viewport.value = {
        x: Number(v.x ?? 0),
        y: Number(v.y ?? 0),
        zoom: Number(v.zoom ?? 1),
      }
      selectedNodeIds.value = []
      selectedEdgeIds.value = []
      history.reset()
    } catch (err) {
      error.value = err instanceof Error ? err.message : '加载画布失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  // ---------------------------------------------------------------- 视口
  const persistViewport = useDebouncedTask(async () => {
    if (!projectId.value) return
    await canvasApi.saveViewport(projectId.value, viewport.value)
  }, 700)

  function setViewport(next: Viewport) {
    viewport.value = { ...next }
    persistViewport.schedule()
  }

  // ---------------------------------------------------------------- 节点
  async function createNode(
    nodeType: NodeType,
    position: { x: number; y: number },
    options: { title?: string; config?: Record<string, unknown> } = {},
  ): Promise<CanvasNode | null> {
    if (!projectId.value) return null
    record('新建节点')
    try {
      const created = await canvasApi.createNode(projectId.value, {
        node_type: nodeType,
        position_x: position.x,
        position_y: position.y,
        title: options.title ?? '',
        config: options.config ?? {},
      })
      nodes.value = [...nodes.value, created]
      selectedNodeIds.value = [created.id]
      selectedEdgeIds.value = []
      return created
    } catch {
      history.undo(snapshot()) // 回滚历史指针，避免无用栈
      return null
    }
  }

  async function updateNode(
    nodeId: string,
    changes: Partial<CanvasNode>,
    options: { record?: boolean } = { record: true },
  ) {
    if (!projectId.value) return
    const index = nodes.value.findIndex((node) => node.id === nodeId)
    if (index < 0) return
    if (options.record !== false) record('更新节点')

    const before = { ...nodes.value[index] }
    nodes.value[index] = { ...before, ...changes }
    try {
      const updated = await canvasApi.updateNode(projectId.value, nodeId, changes)
      nodes.value[index] = updated
    } catch {
      nodes.value[index] = before
    }
  }

  /** 本地移动（拖拽中）不落库，结束时统一批量持久化。 */
  function moveNodeLocally(nodeId: string, position: { x: number; y: number }) {
    const node = nodes.value.find((item) => item.id === nodeId)
    if (!node) return
    node.position_x = position.x
    node.position_y = position.y
  }

  const persistMoves = useDebouncedTask(async (positions: NodePosition[]) => {
    if (!projectId.value || positions.length === 0) return
    saving.value = true
    try {
      await canvasApi.moveNodes(projectId.value, positions)
    } finally {
      saving.value = false
    }
  }, 500)

  /** 拖拽结束：记录历史并防抖同步。 */
  function commitMoves(positions: NodePosition[]) {
    if (positions.length === 0) return
    record('移动节点')
    persistMoves.schedule(positions)
  }

  async function deleteNodes(nodeIds: string[]) {
    if (!projectId.value || nodeIds.length === 0) return
    record('删除节点')
    const removedEdges = edges.value.filter(
      (edge) => nodeIds.includes(edge.source_node_id) || nodeIds.includes(edge.target_node_id),
    )
    nodes.value = nodes.value.filter((node) => !nodeIds.includes(node.id))
    const removedIds = new Set(removedEdges.map((edge) => edge.id))
    edges.value = edges.value.filter((edge) => !removedIds.has(edge.id))
    selectedNodeIds.value = []
    selectedEdgeIds.value = []
    try {
      if (nodeIds.length === 1) {
        await canvasApi.deleteNode(projectId.value, nodeIds[0])
      } else {
        await canvasApi.batchDeleteNodes(projectId.value, nodeIds)
      }
    } catch {
      await loadCanvas(projectId.value)
    }
  }

  async function duplicateNode(nodeId: string) {
    if (!projectId.value) return null
    record('复制节点')
    try {
      const clone = await canvasApi.duplicateNode(projectId.value, nodeId)
      nodes.value = [...nodes.value, clone]
      // 复制可能带回新的入边，重新拉取一次保证一致
      const fresh = await canvasApi.getCanvas(projectId.value)
      edges.value = fresh.edges
      return clone
    } catch {
      return null
    }
  }

  // ---------------------------------------------------------------- 连线
  async function connect(
    sourceNodeId: string,
    sourceHandle: string,
    targetNodeId: string,
    targetHandle: string,
  ): Promise<CanvasEdge | null> {
    if (!projectId.value) return null
    record('新建连线')
    try {
      const edge = await canvasApi.createEdge(projectId.value, {
        source_node_id: sourceNodeId,
        source_handle: sourceHandle,
        target_node_id: targetNodeId,
        target_handle: targetHandle,
      })
      edges.value = [...edges.value, edge]
      // 后端会标脏目标与其下游，刷新状态
      const fresh = await canvasApi.getCanvas(projectId.value)
      nodes.value = fresh.nodes
      return edge
    } catch {
      return null
    }
  }

  async function deleteEdges(edgeIds: string[]) {
    if (!projectId.value || edgeIds.length === 0) return
    record('删除连线')
    edges.value = edges.value.filter((edge) => !edgeIds.includes(edge.id))
    selectedEdgeIds.value = []
    try {
      await Promise.all(edgeIds.map((id) => canvasApi.deleteEdge(projectId.value as string, id)))
    } catch {
      await loadCanvas(projectId.value)
    }
  }

  // ---------------------------------------------------------------- 打组
  async function groupNodes(nodeIds: string[]) {
    if (!projectId.value || nodeIds.length === 0) return null
    record('打组')
    try {
      const group = await canvasApi.createGroup(projectId.value, nodeIds)
      const fresh = await canvasApi.getCanvas(projectId.value)
      nodes.value = fresh.nodes
      edges.value = fresh.edges
      selectedNodeIds.value = [group.id]
      return group
    } catch {
      return null
    }
  }

  async function ungroup(groupId: string) {
    if (!projectId.value) return
    record('解组')
    try {
      await canvasApi.ungroup(projectId.value, groupId)
      const fresh = await canvasApi.getCanvas(projectId.value)
      nodes.value = fresh.nodes
      edges.value = fresh.edges
      selectedNodeIds.value = []
    } catch {
      await loadCanvas(projectId.value)
    }
  }

  // ---------------------------------------------------------------- 选中 / 历史
  function setSelection(nodeIds: string[], edgeIds: string[] = []) {
    selectedNodeIds.value = nodeIds
    selectedEdgeIds.value = edgeIds
  }

  function clearSelection() {
    selectedNodeIds.value = []
    selectedEdgeIds.value = []
  }

  function undo() {
    const target = history.undo(snapshot())
    if (target) applyGraph(target)
  }

  function redo() {
    const target = history.redo(snapshot())
    if (target) applyGraph(target)
  }

  // ---------------------------------------------------------------- 局部状态
  function setNodeStatus(nodeId: string, status: NodeStatus) {
    const node = nodes.value.find((item) => item.id === nodeId)
    if (node) node.status = status
  }

  // ---------------------------------------------------------------- M3 节点执行
  /** 本地先用最新节点数据替换（运行完成后刷新 Takes）。 */
  function applyNodes(nextNodes: CanvasNode[]) {
    nodes.value = nextNodes
  }

  /** 从后端重新拉取整张画布（产物、状态、连线都可能变化）。 */
  async function refreshCanvas() {
    if (!projectId.value) return
    const data = await canvasApi.getCanvas(projectId.value)
    nodes.value = data.nodes
    edges.value = data.edges
  }

  /** 运行单个节点，返回 Job（前端凭 job.id 轮询进度）。 */
  async function runNode(nodeId: string): Promise<JobCreateResponse | null> {
    if (!projectId.value) return null
    setNodeStatus(nodeId, 'running')
    try {
      return await nodeRunApi.run(projectId.value, nodeId)
    } catch {
      setNodeStatus(nodeId, 'error')
      return null
    }
  }

  /** 从当前节点起局部重算下游。 */
  async function runDownstream(
    nodeId: string,
    includeSelf = true,
  ): Promise<JobCreateResponse | null> {
    if (!projectId.value) return null
    try {
      return await nodeRunApi.runDownstream(projectId.value, nodeId, {
        include_self: includeSelf,
      })
    } catch {
      return null
    }
  }

  /** 脚本分镜一键铺到画布。 */
  async function expandScript(
    nodeId: string,
    options: { create_video?: boolean; create_audio?: boolean; title_prefix?: string } = {},
  ): Promise<JobCreateResponse | null> {
    if (!projectId.value) return null
    try {
      const job = await nodeRunApi.expandScript(projectId.value, nodeId, options)
      await refreshCanvas()
      return job
    } catch {
      return null
    }
  }

  /** 把某个 Take 设为节点选中版本。 */
  async function selectTake(nodeId: string, takeId: string) {
    await updateNode(nodeId, { selected_take_id: takeId }, { record: false })
  }

  function reset() {
    projectId.value = null
    projectName.value = ''
    nodes.value = []
    edges.value = []
    viewport.value = { ...DEFAULT_VIEWPORT }
    selectedNodeIds.value = []
    selectedEdgeIds.value = []
    history.reset()
  }

  return {
    // 状态
    projectId,
    projectName,
    nodes,
    edges,
    viewport,
    selectedNodeIds,
    selectedEdgeIds,
    loading,
    saving,
    error,
    // 派生
    currentNode,
    nodeMap,
    staleCount,
    canUndo,
    canRedo,
    // 读取
    loadCanvas,
    // 视口
    setViewport,
    flushViewport: persistViewport.flush,
    // 节点
    createNode,
    updateNode,
    moveNodeLocally,
    commitMoves,
    deleteNodes,
    duplicateNode,
    // 连线
    connect,
    deleteEdges,
    // 打组
    groupNodes,
    ungroup,
    // 选中
    setSelection,
    clearSelection,
    // 历史
    undo,
    redo,
    // 执行（M3）
    runNode,
    runDownstream,
    expandScript,
    selectTake,
    applyNodes,
    refreshCanvas,
    // 其他
    setNodeStatus,
    reset,
  }
})

export { DEFAULT_VIEWPORT }
