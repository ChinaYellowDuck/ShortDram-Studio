<script setup lang="ts">
/** 图片节点：角色三视图 / 场景参考，支持多版 Takes 与参考图输入。 */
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

const inputs: [string, 'text' | 'image'][] = [
  ['prompt_in', 'text'],
  ['ref_images', 'image'],
]
const outputs: [string, 'image'][] = [['image_out', 'image']]

/** 当前采用的 Take 的图片地址。 */
const previewUrl = computed(() => {
  const takes = props.node.takes ?? []
  const selected = takes.find((take) => take.id === props.node.selected_take_id)
  return selected?.file_url ?? selected?.thumbnail_url ?? null
})

const prompt = computed(() => String(props.node.config?.prompt ?? ''))
const takeCount = computed(() => (props.node.takes ?? []).length)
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
    <div class="preview">
      <img v-if="previewUrl" :src="previewUrl" :alt="node.title" class="preview-img" />
      <span v-else class="preview-empty">🖼️</span>
      <span v-if="takeCount > 0" class="take-badge">{{ takeCount }} 版</span>
    </div>
    <p v-if="prompt" class="prompt">{{ prompt }}</p>
    <p v-else class="placeholder">文生图 / 图生图 · 上传或连入参考图</p>
  </NodeShell>
</template>

<style scoped>
.preview {
  position: relative;
  display: grid;
  place-items: center;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-sm);
}

.preview-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.preview-empty {
  font-size: 26px;
  opacity: 0.25;
}

.take-badge {
  position: absolute;
  right: 5px;
  bottom: 5px;
  padding: 1px 6px;
  font-size: 10px;
  color: var(--sd-text-secondary);
  background-color: rgba(7, 8, 12, 0.75);
  border-radius: var(--sd-radius-full);
}

.prompt {
  display: -webkit-box;
  margin-top: 6px;
  overflow: hidden;
  font-size: 11px;
  line-height: 1.5;
  color: var(--sd-text-secondary);
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.placeholder {
  margin-top: 6px;
  font-size: 10px;
  color: var(--sd-text-disabled);
}
</style>
