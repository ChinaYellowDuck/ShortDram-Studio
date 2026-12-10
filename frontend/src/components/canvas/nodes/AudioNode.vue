<script setup lang="ts">
/** 音频节点：TTS 配音 / BGM，节点内试听并展示精确时长。 */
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

const inputs: [string, 'text'][] = [['text_in', 'text']]
const outputs: [string, 'audio'][] = [['audio_out', 'audio']]

const audioUrl = computed(() => {
  const takes = props.node.takes ?? []
  const selected = takes.find((take) => take.id === props.node.selected_take_id)
  return selected?.file_url ?? null
})

const voice = computed(() => String(props.node.config?.voice ?? 'default'))
const emotion = computed(() => String(props.node.config?.emotion ?? '平静'))

/** 展示 mm:ss 时长。 */
const durationLabel = computed(() => {
  const takes = props.node.takes ?? []
  const selected = takes.find((take) => take.id === props.node.selected_take_id)
  const ms = selected?.duration_ms
  if (!ms) return '--:--'
  const totalSeconds = Math.round(ms / 1000)
  const mm = String(Math.floor(totalSeconds / 60)).padStart(2, '0')
  const ss = String(totalSeconds % 60).padStart(2, '0')
  return `${mm}:${ss}`
})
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
    <div class="waveform">
      <span v-for="index in 24" :key="index" class="wave-bar" :style="{ height: `${8 + ((index * 7) % 22)}px` }" />
    </div>

    <audio v-if="audioUrl" :src="audioUrl" class="audio-player" controls preload="metadata" />

    <div class="meta-row">
      <span class="chip">音色 {{ voice }}</span>
      <span class="chip">{{ emotion }}</span>
      <span class="chip is-duration">{{ durationLabel }}</span>
    </div>
  </NodeShell>
</template>

<style scoped>
.waveform {
  display: flex;
  gap: 2px;
  align-items: flex-end;
  justify-content: center;
  height: 40px;
  padding: 0 4px;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-sm);
}

.wave-bar {
  width: 3px;
  background: linear-gradient(180deg, var(--sd-node-audio), rgba(251, 191, 36, 0.25));
  border-radius: var(--sd-radius-full);
  opacity: 0.75;
}

.audio-player {
  width: 100%;
  height: 28px;
  margin-top: 6px;
}

.meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}

.chip {
  padding: 1px 6px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-full);
}

.chip.is-duration {
  font-family: var(--sd-font-mono);
  color: var(--sd-node-audio);
  background-color: rgba(251, 191, 36, 0.12);
}
</style>
