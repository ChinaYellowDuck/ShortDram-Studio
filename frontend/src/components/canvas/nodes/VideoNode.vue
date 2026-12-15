<script setup lang="ts">
/** 视频节点：首尾帧 / 图生视频，节点内直接播放，支持多版 Takes 对比。 */
import { computed, ref } from 'vue'

import type { CanvasNode, NodeTake, NodeProgress } from '@/types/canvas'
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
  selectTake: [takeId: string]
}>()

const inputs: [string, 'text' | 'image'][] = [
  ['prompt_in', 'text'],
  ['first_frame', 'image'],
  ['last_frame', 'image'],
  ['ref_images', 'image'],
]
const outputs: [string, 'video'][] = [['video_out', 'video']]

/** 切换「当前预览的 Take」——未选中星标时用节点当前采用版本 */
const previewTakeId = ref<string | null>(null)

const takes = computed<NodeTake[]>(() => props.node.takes ?? [])

const activeTake = computed<NodeTake | null>(() => {
  const list = takes.value
  if (list.length === 0) return null
  const explicit = list.find((take) => take.id === previewTakeId.value)
  if (explicit) return explicit
  const selected = list.find((take) => take.id === props.node.selected_take_id)
  return selected ?? list[list.length - 1]
})

const videoUrl = computed(() => activeTake.value?.file_url ?? null)

const aspectRatio = computed(() => String(props.node.config?.aspect_ratio ?? '9:16'))
const durationSec = computed(() => Number(props.node.config?.duration ?? 5))
const camera = computed(() => String(props.node.config?.camera ?? '推镜'))
const model = computed(() => String(props.node.config?.model ?? 'mock'))
const isPlaceholder = computed(() => {
  const meta = activeTake.value?.meta as { provider_meta?: { placeholder?: boolean } } | undefined
  return Boolean(meta?.provider_meta?.placeholder)
})

function pickTake(take: NodeTake) {
  previewTakeId.value = take.id
}

function adoptTake(take: NodeTake) {
  emit('selectTake', take.id)
}
</script>

<template>
  <NodeShell
    :node="node"
    :selected="selected"
    :progress="progress"
    :inputs="inputs"
    :outputs="outputs"
    runnable
    @cancel-run="emit('cancelRun')"
    @run="emit('run', $event)"
    @duplicate="emit('duplicate', $event)"
    @remove="emit('remove', $event)"
  >
    <div class="preview" :style="{ aspectRatio: aspectRatio.replace(':', ' / ') }">
      <video
        v-if="videoUrl"
        :key="videoUrl"
        :src="videoUrl"
        class="preview-video"
        controls
        preload="metadata"
        playsinline
      />
      <span v-else class="preview-empty">🎬</span>

      <span v-if="isPlaceholder && videoUrl" class="placeholder-tag" title="本机未安装 ffmpeg，此为占位容器">
        占位
      </span>
    </div>

    <div class="meta-row">
      <span class="chip">{{ aspectRatio }}</span>
      <span class="chip">{{ durationSec }}s</span>
      <span class="chip">{{ camera }}</span>
      <span class="chip is-model">{{ model.replace('mock-video-', '') }}</span>
    </div>

    <!-- 多版 Takes 缩略切换 -->
    <div v-if="takes.length > 1" class="takes-strip">
      <button
        v-for="(take, index) in takes"
        :key="take.id"
        class="take-chip"
        :class="{ 'is-active': take.id === activeTake?.id, 'is-adopted': take.id === node.selected_take_id }"
        type="button"
        :title="`第 ${index + 1} 版 · 点击预览`"
        @click.stop="pickTake(take)"
        @dblclick.stop="adoptTake(take)"
      >
        {{ index + 1 }}
      </button>
    </div>
  </NodeShell>
</template>

<style scoped>
.preview {
  position: relative;
  display: grid;
  place-items: center;
  max-height: 240px;
  overflow: hidden;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-sm);
}

.preview-video {
  width: 100%;
  height: 100%;
  object-fit: contain;
  background-color: var(--sd-video-poster-bg);
}

.preview-empty {
  font-size: 26px;
  opacity: 0.25;
}

.placeholder-tag {
  position: absolute;
  top: 5px;
  right: 5px;
  padding: 1px 6px;
  font-size: 9px;
  color: var(--sd-badge-text);
  background-color: var(--sd-badge-glass-strong);
  border: 1px solid var(--sd-audio-border);
  border-radius: var(--sd-radius-full);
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
  background-color: var(--sd-video-soft);
}

.takes-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}

.take-chip {
  min-width: 22px;
  height: 20px;
  font-family: var(--sd-font-mono);
  font-size: 10px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background-color: var(--sd-bg-elevated);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.take-chip:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-border-strong);
}

.take-chip.is-active {
  color: var(--sd-text-primary);
  border-color: var(--sd-node-video);
}

.take-chip.is-adopted {
  color: var(--sd-node-video);
  background-color: var(--sd-video-soft-strong);
}
</style>
