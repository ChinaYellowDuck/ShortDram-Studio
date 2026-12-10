<script setup lang="ts">
/** 视频节点：首尾帧 / 图生视频，节点内直接播放。 */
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
  ['first_frame', 'image'],
  ['last_frame', 'image'],
  ['ref_images', 'image'],
]
const outputs: [string, 'video'][] = [['video_out', 'video']]

const videoUrl = computed(() => {
  const takes = props.node.takes ?? []
  const selected = takes.find((take) => take.id === props.node.selected_take_id)
  return selected?.file_url ?? null
})

const aspectRatio = computed(() => String(props.node.config?.aspect_ratio ?? '9:16'))
const durationSec = computed(() => Number(props.node.config?.duration ?? 5))
const model = computed(() => String(props.node.config?.model ?? 'mock'))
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
    <div class="preview" :style="{ aspectRatio: aspectRatio.replace(':', ' / ') }">
      <video v-if="videoUrl" :src="videoUrl" class="preview-video" controls preload="metadata" />
      <span v-else class="preview-empty">🎬</span>
    </div>

    <div class="meta-row">
      <span class="chip">{{ aspectRatio }}</span>
      <span class="chip">{{ durationSec }}s</span>
      <span class="chip is-model">{{ model }}</span>
    </div>
  </NodeShell>
</template>

<style scoped>
.preview {
  display: grid;
  place-items: center;
  max-height: 220px;
  overflow: hidden;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-sm);
}

.preview-video {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.preview-empty {
  font-size: 26px;
  opacity: 0.25;
}

.meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}

.chip {
  padding: 1px 6px;
  font-family: var(--sd-font-mono);
  font-size: 10px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-full);
}

.chip.is-model {
  color: var(--sd-node-video);
  background-color: rgba(244, 114, 182, 0.12);
}
</style>
