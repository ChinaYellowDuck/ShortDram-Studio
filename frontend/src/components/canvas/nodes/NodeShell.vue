<script setup lang="ts">
/**
 * 节点外壳：类型色标题栏、状态指示灯、输入/输出端口（handles）、快捷操作栏。
 *
 * 所有 5 类节点共用此外壳，各自只提供主体插槽，保证视觉与交互一致。
 */
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'

import type { CanvasNode, DataType, NodeType } from '@/types/canvas'
import type { JobStatus } from '@/types/job'
import { themeTokenColors } from '@/composables/useThemeColors'
import NodeRunProgress from '../NodeRunProgress.vue'
import {
  NODE_TYPE_ICONS,
  STATUS_META,
} from './nodeMeta'

const props = defineProps<{
  node: CanvasNode
  selected?: boolean
  /** 输入端口定义：[handleId, 数据类型] */
  inputs?: [string, DataType][]
  /** 输出端口定义：[handleId, 数据类型] */
  outputs?: [string, DataType][]
  /** 是否允许在标题栏显示运行按钮（group 节点不显示） */
  runnable?: boolean
  /** M3：运行进度状态（可选） */
  progress?: {
    status: JobStatus
    progress: number
    stage: string
    error: string | null
    running: boolean
  }
}>()

const emit = defineEmits<{
  run: [node: CanvasNode]
  duplicate: [node: CanvasNode]
  remove: [node: CanvasNode]
  cancelRun: []
}>()

const nodeType = computed(() => props.node.node_type as NodeType)
const colors = themeTokenColors()
// 主题色取自 CSS 变量；若运行时尚未挂载样式，回退到静态令牌值
const accent = computed(() => colors.value.nodes[nodeType.value] ?? 'var(--sd-node-group)')
const icon = computed(() => NODE_TYPE_ICONS[nodeType.value] ?? '◻')
const statusMeta = computed(() => {
  const meta = STATUS_META[props.node.status] ?? STATUS_META.idle
  return {
    ...meta,
    color: colors.value.status[props.node.status] ?? meta.color,
  }
})
const isGroup = computed(() => props.node.node_type === 'group')

/** 端口颜色跟随主题（DATA_TYPE_COLORS 仅作 SSR/初始兜底）。 */
function portColor(dataType: DataType): string {
  return colors.value.ports[dataType] ?? 'var(--sd-node-group)'
}

/** 端口垂直分布：让多个输入/输出均匀落在左右两侧。 */
function offset(index: number, total: number): string {
  const percent = total === 1 ? 50 : 24 + (index * 52) / (total - 1)
  return `${percent}%`
}

const inputPorts = computed(() => props.inputs ?? [])
const outputPorts = computed(() => props.outputs ?? [])
</script>

<template>
  <div
    class="studio-node"
    :class="[`type-${nodeType}`, { 'is-selected': selected, 'is-group': isGroup }]"
    :style="{ '--accent': accent, width: `${node.width ?? 280}px` }"
  >
    <!-- 输入端口 -->
    <Handle
      v-for="([handleId, dataType], index) in inputPorts"
      :key="`in-${handleId}`"
      :id="handleId"
      type="target"
      :position="Position.Left"
      :style="{
        top: offset(index, inputPorts.length),
        background: portColor(dataType),
        borderColor: portColor(dataType),
      }"
      class="port"
      :title="`${handleId} · ${dataType}`"
    />

    <!-- 标题栏 -->
    <header class="node-header" :style="{ background: `linear-gradient(90deg, ${accent}22, transparent)` }">
      <span class="node-icon" :style="{ color: accent }">{{ icon }}</span>
      <span class="node-title" :title="node.title">{{ node.title || '未命名' }}</span>

      <span class="status-light" :style="{ background: statusMeta.color }" :title="statusMeta.label" />

      <div v-if="!isGroup" class="quick-actions">
        <button
          v-if="runnable"
          class="quick-btn"
          type="button"
          title="运行节点（M3 接入执行引擎）"
          @click.stop="emit('run', node)"
        >
          ▶
        </button>
        <button class="quick-btn" type="button" title="复制分支" @click.stop="emit('duplicate', node)">
          ⧉
        </button>
        <button
          class="quick-btn is-danger"
          type="button"
          title="删除节点"
          @click.stop="emit('remove', node)"
        >
          ✕
        </button>
      </div>
    </header>

    <!-- 主体插槽 -->
    <div class="node-body">
      <slot />
      <NodeRunProgress
        v-if="progress && (progress.running || progress.status === 'failed')"
        :status="progress.status"
        :progress="progress.progress"
        :stage="progress.stage"
        :error="progress.error"
        @cancel="emit('cancelRun')"
      />
    </div>

    <!-- 输出端口 -->
    <Handle
      v-for="([handleId, dataType], index) in outputPorts"
      :key="`out-${handleId}`"
      :id="handleId"
      type="source"
      :position="Position.Right"
      :style="{
        top: offset(index, outputPorts.length),
        background: portColor(dataType),
        borderColor: portColor(dataType),
      }"
      class="port"
      :title="`${handleId} · ${dataType}`"
    />

    <slot name="overlay" />
  </div>
</template>

<style scoped>
.studio-node {
  position: relative;
  display: flex;
  flex-direction: column;
  overflow: visible;
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-md);
  box-shadow: var(--sd-shadow-sm);
  transition: border-color var(--sd-duration-fast) var(--sd-ease),
    box-shadow var(--sd-duration-fast) var(--sd-ease);
}

.studio-node:hover {
  border-color: var(--sd-border-strong);
}

.studio-node.is-selected {
  border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent), var(--sd-shadow-md);
}

.studio-node.is-group {
  background-color: var(--sd-group-surface);
  border-style: dashed;
  border-radius: var(--sd-radius-lg);
  backdrop-filter: blur(2px);
}

.node-header {
  display: flex;
  gap: 6px;
  align-items: center;
  padding: 7px 9px;
  border-bottom: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-md) var(--sd-radius-md) 0 0;
}

.node-icon {
  flex-shrink: 0;
  font-family: var(--sd-font-mono);
  font-size: 12px;
  font-weight: 700;
}

.node-title {
  flex: 1;
  overflow: hidden;
  font-size: 12px;
  font-weight: 600;
  color: var(--sd-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-light {
  flex-shrink: 0;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  box-shadow: 0 0 6px currentColor;
}

.quick-actions {
  display: flex;
  gap: 2px;
  opacity: 0;
  transition: opacity var(--sd-duration-fast) var(--sd-ease);
}

.studio-node:hover .quick-actions,
.studio-node.is-selected .quick-actions {
  opacity: 1;
}

.quick-btn {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: none;
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.quick-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.quick-btn.is-danger:hover {
  color: var(--sd-danger);
}

.node-body {
  flex: 1;
  padding: 9px;
  overflow: hidden;
}

/* ---- 端口 ---- */
.port {
  width: 9px;
  height: 9px;
  border: 2px solid var(--sd-bg-canvas);
  border-radius: 50%;
  transition: transform var(--sd-duration-fast) var(--sd-ease);
}

.port:hover {
  transform: scale(1.45);
}
</style>
