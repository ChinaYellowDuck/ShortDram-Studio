<script setup lang="ts">
/** 文本节点：Prompt / 剧情 / 旁白，支持 LLM 扩写（M3 接入）。 */
import { computed } from 'vue'

import type { CanvasNode } from '@/types/canvas'
import type { NodeProgress } from '@/types/canvas'
import NodeShell from './NodeShell.vue'

const props = defineProps<{
  node: CanvasNode
  selected?: boolean
  progress?: NodeProgress
}>()
const emit = defineEmits<{
  run: [node: CanvasNode]
  duplicate: [node: CanvasNode]
  remove: [node: CanvasNode]
  cancelRun: []
}>()

const text = computed(() => {
  const raw = props.node.config?.text ?? props.node.config?.prompt ?? ''
  return String(raw)
})

const inputs: [string, 'text'][] = [['text_in', 'text']]
const outputs: [string, 'text'][] = [['text_out', 'text']]
</script>

<template>
  <NodeShell
    :node="node"
    :selected="selected"
    :inputs="inputs"
    :outputs="outputs"
    :progress="progress"
    runnable
    @cancel-run="emit('cancelRun')"
    @run="emit('run', $event)"
    @duplicate="emit('duplicate', $event)"
    @remove="emit('remove', $event)"
  >
    <p v-if="text" class="text-content">{{ text }}</p>
    <p v-else class="placeholder">点击右侧抽屉输入 Prompt / 剧情 / 旁白…</p>
  </NodeShell>
</template>

<style scoped>
.text-content {
  display: -webkit-box;
  overflow: hidden;
  font-size: 12px;
  line-height: 1.6;
  color: var(--sd-text-secondary);
  white-space: pre-wrap;
  -webkit-line-clamp: 6;
  -webkit-box-orient: vertical;
}

.placeholder {
  font-size: 11px;
  line-height: 1.6;
  color: var(--sd-text-disabled);
}
</style>
