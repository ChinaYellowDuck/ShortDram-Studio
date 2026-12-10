/**
 * 无限画布交互逻辑（与视图解耦）。
 *
 * 负责：快捷菜单、节点增删、拖拽提交、连线预校验、打组/解组、
 * 缩放控制、视口同步。视图组件只绑定 refs 与模板。
 */
import { useVueFlow, type Connection, type Edge, type Node } from '@vue-flow/core'
import { ElMessage } from 'element-plus'
import { computed, nextTick, ref, watch } from 'vue'

import { isConnectionAllowed } from '@/api/canvas'
import { useCanvasKeyboard } from '@/composables/useCanvasKeyboard'
import { useJobPolling, type JobPollState } from '@/composables/useJobPolling'
import { useCanvasStore } from '@/stores/canvas'
import type { CanvasNode, NodeType } from '@/types/canvas'

import type { Component, Ref } from 'vue'
import AudioNode from '@/components/canvas/nodes/AudioNode.vue'
import GroupNode from '@/components/canvas/nodes/GroupNode.vue'
import ImageNode from '@/components/canvas/nodes/ImageNode.vue'
import ScriptNode from '@/components/canvas/nodes/ScriptNode.vue'
import TextNode from '@/components/canvas/nodes/TextNode.vue'
import VideoNode from '@/components/canvas/nodes/VideoNode.vue'

export interface PaletteItem {
  type: NodeType
  label: string
  icon: string
  hint: string
}

export const PALETTE_ITEMS: PaletteItem[] = [
  { type: 'text', label: '文本', icon: 'T', hint: 'Prompt / 剧情 / 旁白' },
  { type: 'image', label: '图片', icon: '▣', hint: '角色三视图 / 场景参考' },
  { type: 'video', label: '视频', icon: '▶', hint: '首尾帧 / 图生视频' },
  { type: 'audio', label: '音频', icon: '♪', hint: 'TTS 配音 / BGM' },
  { type: 'script', label: '脚本', icon: '☰', hint: '分镜脚本枢纽' },
]

const EDGE_COLORS: Record<string, string> = {
  text: '#60a5fa',
  image: '#34d399',
  video: '#f472b6',
  audio: '#fbbf24',
  script: '#a78bfa',
}

export function useInfiniteCanvas(wrapper: Ref<HTMLElement | null>) {
  const store = useCanvasStore()
  const flow = useVueFlow()
  const polling = useJobPolling()

  // -------------------------------------------------------------- 快捷菜单
  const menuVisible = ref(false)
  const menuPosition = ref({ x: 0, y: 0 })
  const menuFlowPosition = ref({ x: 0, y: 0 })

  function openNodeMenu(event: MouseEvent) {
    event.preventDefault()
    const bounds = wrapper.value?.getBoundingClientRect()
    if (!bounds) return
    menuPosition.value = { x: event.clientX - bounds.left, y: event.clientY - bounds.top }
    menuFlowPosition.value = flow.project({
      x: event.clientX - bounds.left,
      y: event.clientY - bounds.top,
    })
    menuVisible.value = true
  }

  function closeMenu() {
    menuVisible.value = false
  }

  function labelOf(type: NodeType): string {
    return PALETTE_ITEMS.find((item) => item.type === type)?.label ?? type
  }

  async function addNode(type: NodeType) {
    const position = {
      x: Math.round(menuFlowPosition.value.x),
      y: Math.round(menuFlowPosition.value.y),
    }
    closeMenu()
    const created = await store.createNode(type, position)
    if (created) ElMessage.success(`已创建${labelOf(type)}节点`)
  }

  async function addNodeAtCenter(type: NodeType) {
    const bounds = wrapper.value?.getBoundingClientRect()
    const centerX = bounds ? bounds.width / 2 : 400
    const centerY = bounds ? bounds.height / 2 : 300
    const projected = flow.project({ x: centerX, y: centerY })
    const created = await store.createNode(type, {
      x: Math.round(projected.x),
      y: Math.round(projected.y),
    })
    if (created) ElMessage.success(`已创建${labelOf(type)}节点`)
  }

  // -------------------------------------------------------------- 视图模型
  const flowNodes = computed<Node[]>(() =>
    store.nodes.map((node) => ({
      id: node.id,
      type: node.node_type,
      position: { x: node.position_x, y: node.position_y },
      data: { node, selected: store.selectedNodeIds.includes(node.id) },
      selected: store.selectedNodeIds.includes(node.id),
      draggable: !node.locked,
      style: node.node_type === 'group' ? { zIndex: -1 } : undefined,
    })),
  )

  const flowEdges = computed<Edge[]>(() =>
    store.edges.map((edge) => ({
      id: edge.id,
      source: edge.source_node_id,
      sourceHandle: edge.source_handle,
      target: edge.target_node_id,
      targetHandle: edge.target_handle,
      type: 'smoothstep',
      animated: edge.data_type === 'video' || edge.data_type === 'audio',
      selected: store.selectedEdgeIds.includes(edge.id),
      style: {
        stroke: EDGE_COLORS[edge.data_type] ?? '#64748b',
        strokeWidth: 1.6,
      },
      markerEnd: 'url(#studio-arrow)',
    })),
  )

  const groupChildCounts = computed<Record<string, number>>(() => {
    const counts: Record<string, number> = {}
    for (const node of store.nodes) {
      if (node.parent_group_id) {
        counts[node.parent_group_id] = (counts[node.parent_group_id] ?? 0) + 1
      }
    }
    return counts
  })

  const zoomLabel = computed(() => `${Math.round((flow.viewport.value.zoom ?? 1) * 100)}%`)

  // -------------------------------------------------------------- 拖拽
  function onNodeDrag(event: { nodes: Node[] }) {
    for (const node of event.nodes) {
      store.moveNodeLocally(node.id, { x: node.position.x, y: node.position.y })
    }
  }

  function onNodeDragStop(event: { nodes: Node[] }) {
    store.commitMoves(
      event.nodes.map((node) => ({
        id: node.id,
        position_x: Math.round(node.position.x),
        position_y: Math.round(node.position.y),
      })),
    )
  }

  // -------------------------------------------------------------- 连线
  async function onConnect(connection: Connection) {
    const source = store.nodes.find((node) => node.id === connection.source)
    const target = store.nodes.find((node) => node.id === connection.target)
    if (!source || !target) return

    const allowed = isConnectionAllowed(
      source.node_type as NodeType,
      connection.sourceHandle ?? '',
      target.node_type as NodeType,
      connection.targetHandle ?? '',
    )
    if (!allowed) {
      ElMessage.warning('端口类型不兼容，请连接到匹配类型的端口')
      return
    }

    await store.connect(
      connection.source,
      connection.sourceHandle ?? '',
      connection.target,
      connection.targetHandle ?? '',
    )
  }

  function onSelectionChange(payload: { nodes: Node[]; edges: Edge[] }) {
    store.setSelection(
      payload.nodes.map((node) => node.id),
      payload.edges.map((edge) => edge.id),
    )
  }

  // -------------------------------------------------------------- 快捷操作
  async function handleDelete() {
    const nodeIds = [...store.selectedNodeIds]
    const edgeIds = [...store.selectedEdgeIds]
    if (nodeIds.length === 0 && edgeIds.length === 0) return
    if (nodeIds.length > 0) await store.deleteNodes(nodeIds)
    if (edgeIds.length > 0) await store.deleteEdges(edgeIds)
  }

  async function handleGroup() {
    if (store.selectedNodeIds.length === 0) {
      ElMessage.info('请先框选或按住 Shift 选中要打组的节点')
      return
    }
    const group = await store.groupNodes(store.selectedNodeIds)
    if (group) ElMessage.success('已打组')
  }

  async function handleDuplicate(node: CanvasNode) {
    await store.duplicateNode(node.id)
  }

  async function handleRemoveNode(node: CanvasNode) {
    await store.deleteNodes([node.id])
  }

  /** 运行节点：提交 Job → 轮询进度 → 完成后刷新 Takes。 */
  async function handleRunNode(node: CanvasNode) {
    if (node.node_type === 'video') {
      ElMessage.info('视频节点执行将在 M4 交付')
      return
    }
    if (node.node_type === 'group') {
      ElMessage.info('分组容器不可直接执行，请运行组内节点')
      return
    }

    const job = await store.runNode(node.id)
    if (!job) return

    ElMessage.info(`「${node.title || labelOf(node.node_type as NodeType)}」已提交执行`)
    polling.start(`node:${node.id}`, job, {
      onUpdate: (latest) => {
        store.setNodeStatus(node.id, latest.status === 'running' ? 'running' : 'idle')
      },
      onFinish: async (latest) => {
        await store.refreshCanvas()
        if (latest.status === 'success') {
          ElMessage.success(`「${node.title}」执行完成`)
        } else if (latest.status === 'failed') {
          ElMessage.error(`执行失败：${latest.error_message ?? '未知错误'}`)
        }
      },
    })
  }

  /** 局部重算下游。 */
  async function handleRunDownstream(node: CanvasNode, includeSelf = true) {
    const job = await store.runDownstream(node.id, includeSelf)
    if (!job) return
    ElMessage.info('已提交局部重算任务')
    polling.start(`downstream:${node.id}`, job, {
      onFinish: async (latest) => {
        await store.refreshCanvas()
        if (latest.status === 'success') {
          const total = (latest.result?.total as number | undefined) ?? 0
          ElMessage.success(`局部重算完成，共执行 ${total} 个节点`)
        } else if (latest.status === 'failed') {
          ElMessage.error(`局部重算失败：${latest.error_message ?? '未知错误'}`)
        }
      },
    })
  }

  async function handleUngroup(node: CanvasNode) {
    await store.ungroup(node.id)
    ElMessage.success('已解组')
  }

  async function handleCollapse(node: CanvasNode) {
    await store.updateNode(node.id, { collapsed: !node.collapsed }, { record: false })
  }

  /** 脚本分镜一键铺画布。 */
  async function handleExpandScript(node: CanvasNode) {
    const job = await store.expandScript(node.id, { create_video: true, create_audio: true })
    if (!job) return
    if (job.status === 'failed') {
      ElMessage.error(`一键展开失败：${job.error_message ?? '未知错误'}`)
      return
    }
    await store.refreshCanvas()
    const shots = (job.result?.shot_count as number | undefined) ?? 0
    ElMessage.success(`已展开 ${shots} 个镜头到画布`)
  }

  // -------------------------------------------------------------- 视图控制
  function zoomIn() {
    flow.zoomIn({ duration: 160 })
  }

  function zoomOut() {
    flow.zoomOut({ duration: 160 })
  }

  function fitView() {
    flow.fitView({ padding: 0.2, duration: 250 })
  }

  function resetViewport() {
    flow.setViewport({ x: 0, y: 0, zoom: 1 }, { duration: 200 })
  }

  function onViewportChange(transform: { x: number; y: number; zoom: number }) {
    store.setViewport({ x: transform.x, y: transform.y, zoom: transform.zoom })
  }

  // -------------------------------------------------------------- 运行进度
  /** 取某节点的轮询状态（供节点组件展示进度条）。 */
  function progressFor(nodeId: string): JobPollState {
    return polling.stateOf(`node:${nodeId}`)
  }

  /** 取消某节点的运行任务。 */
  async function cancelRun(nodeId: string) {
    await polling.cancel(`node:${nodeId}`)
  }

  /** 采用某个 Take 作为节点的选中版本。 */
  async function handleSelectTake(takeId: string) {
    const node = store.currentNode ?? store.nodes.find((item) =>
      (item.takes ?? []).some((take) => take.id === takeId),
    )
    if (!node) return
    await store.selectTake(node.id, takeId)
    ElMessage.success('已采用该版本')
  }

  // -------------------------------------------------------------- 键盘
  useCanvasKeyboard({
    onDelete: () => void handleDelete(),
    onGroup: () => void handleGroup(),
    onUndo: () => store.undo(),
    onRedo: () => store.redo(),
    onDuplicate: () => {
      const node = store.currentNode
      if (node) void handleDuplicate(node)
    },
    onEscape: () => {
      closeMenu()
      store.clearSelection()
    },
  })

  // 撤销/重做后回灌 Vue Flow
  watch(
    () => [store.nodes.length, store.edges.length],
    () => {
      void nextTick(() => {
        flow.setNodes(flowNodes.value)
      })
    },
  )

  return {
    store,
    flow,
    menuVisible,
    menuPosition,
    zoomLabel,
    flowNodes,
    flowEdges,
    groupChildCounts,
    nodeTypes: {
      text: TextNode,
      image: ImageNode,
      video: VideoNode,
      audio: AudioNode,
      script: ScriptNode,
      group: GroupNode,
    } as Record<string, Component>,
    openNodeMenu,
    closeMenu,
    addNode,
    addNodeAtCenter,
    onNodeDrag,
    onNodeDragStop,
    onConnect,
    onSelectionChange,
    handleDelete,
    handleGroup,
    handleDuplicate,
    handleRemoveNode,
    handleRunNode,
    handleRunDownstream,
    handleUngroup,
    handleCollapse,
    handleExpandScript,
    progressFor,
    cancelRun,
    handleSelectTake,
    zoomIn,
    zoomOut,
    fitView,
    resetViewport,
    onViewportChange,
  }
}
