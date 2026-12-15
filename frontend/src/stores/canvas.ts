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
import {
  expandScriptAction,
  expandPromptsAction,
  runDownstreamAction,
  runNodeAction,
  selectTakeAction,
  type ExecutionHost,
} from '@/composables/useCanvasExecution'
import { useDebouncedTask } from '@/composables/useDebouncedTask'
import { cloneGraph, toViewport, type CanvasGraphState } from '@/composables/canvasGraph'
import {
  createNodeAction,
  createNodeFromAssetAction,
  deleteNodesAction,
  duplicateNodeAction,
  updateNodeAction,
  type NodeHost,
} from '@/composables/useCanvasNodes'
import {
  connectAction,
  deleteEdgesAction,
  groupNodesAction,
  ungroupAction,
  type GraphHost,
} from '@/composables/useCanvasGraph'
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

const DEFAULT_VIEWPORT: Viewport = { x: 0, y: 0, zoom: 1 }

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
      viewport.value = toViewport(data.viewport)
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
  function nodeHost(): NodeHost {
    return {
      get projectId() {
        return projectId.value
      },
      get nodes() {
        return nodes.value
      },
      get edges() {
        return edges.value
      },
      record,
      setNodes: (next) => {
        nodes.value = next
      },
      setEdges: (next) => {
        edges.value = next
      },
      setSelectedNodes: (ids) => {
        selectedNodeIds.value = ids
      },
      clearSelectedEdges: () => {
        selectedEdgeIds.value = []
      },
      reload: () => (projectId.value ? loadCanvas(projectId.value) : Promise.resolve()),
      rollbackRecord: () => {
        history.undo(snapshot())
      },
    }
  }

  const createNode = (
    nodeType: NodeType,
    position: { x: number; y: number },
    options: { title?: string; config?: Record<string, unknown> } = {},
  ) => createNodeAction(nodeHost(), nodeType, position, options)

  const updateNode = (
    nodeId: string,
    changes: Partial<CanvasNode>,
    options: { record?: boolean } = { record: true },
  ) => updateNodeAction(nodeHost(), nodeId, changes, options)

  const deleteNodes = (nodeIds: string[]) => deleteNodesAction(nodeHost(), nodeIds)
  const duplicateNode = (nodeId: string) => duplicateNodeAction(nodeHost(), nodeId)

  /** v1.1：把资产库条目放入画布（节点的初始 Take 已就绪）。 */
  const addNodeFromAsset = (
    assetId: string,
    position: { x: number; y: number },
    title?: string | null,
  ) => createNodeFromAssetAction(nodeHost(), assetId, position, title)

  /** 拖拽中只改本地坐标，不落库。 */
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

  // ---------------------------------------------------------------- 连线 / 打组
  function graphHost(): GraphHost {
    return {
      get projectId() {
        return projectId.value
      },
      get edges() {
        return edges.value
      },
      get nodes() {
        return nodes.value
      },
      get selectedNodeIds() {
        return selectedNodeIds.value
      },
      get selectedEdgeIds() {
        return selectedEdgeIds.value
      },
      record,
      setEdges: (next) => {
        edges.value = next
      },
      setNodes: (next) => {
        nodes.value = next
      },
      setSelectedNodes: (ids) => {
        selectedNodeIds.value = ids
      },
      clearSelectedEdges: () => {
        selectedEdgeIds.value = []
      },
      reload: () => (projectId.value ? loadCanvas(projectId.value) : Promise.resolve()),
    }
  }

  const connect = (
    sourceNodeId: string,
    sourceHandle: string,
    targetNodeId: string,
    targetHandle: string,
  ) => connectAction(graphHost(), sourceNodeId, sourceHandle, targetNodeId, targetHandle)

  const deleteEdges = (edgeIds: string[]) => deleteEdgesAction(graphHost(), edgeIds)
  const groupNodes = (nodeIds: string[]) => groupNodesAction(graphHost(), nodeIds)
  const ungroup = (groupId: string) => ungroupAction(graphHost(), groupId)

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

  /** 执行动作所需的宿主视图（供 composables/useCanvasExecution 调用）。 */
  function executionHost(): ExecutionHost {
    return {
      get projectId() {
        return projectId.value
      },
      get nodes() {
        return nodes.value
      },
      setNodeStatus,
      applyNodes,
      refreshCanvas,
      updateNode,
    }
  }

  // 执行动作：委托给 composables/useCanvasExecution
  const runNode = (nodeId: string): Promise<JobCreateResponse | null> =>
    runNodeAction(executionHost(), nodeId)
  const runDownstream = (nodeId: string, includeSelf = true) =>
    runDownstreamAction(executionHost(), nodeId, includeSelf)
  const expandScript = (
    nodeId: string,
    options: { create_video?: boolean; create_audio?: boolean; title_prefix?: string } = {},
  ) => expandScriptAction(executionHost(), nodeId, options)
  const expandPrompts = (nodeId: string, options: { register_assets?: boolean } = {}) =>
    expandPromptsAction(executionHost(), nodeId, options)
  const selectTake = (nodeId: string, takeId: string) =>
    selectTakeAction(executionHost(), nodeId, takeId)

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
    addNodeFromAsset,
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
    expandPrompts,
    selectTake,
    applyNodes,
    refreshCanvas,
    // 其他
    setNodeStatus,
    reset,
  }
})

export { DEFAULT_VIEWPORT }
export type { CanvasGraphState }
