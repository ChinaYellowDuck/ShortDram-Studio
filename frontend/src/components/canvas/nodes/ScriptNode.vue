<script setup lang="ts">
/** 脚本节点：影视/短剧分镜枢纽，LLM 生成结构化分镜列表。 */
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
  expand: [node: CanvasNode]
  cancelRun: []
}>()

const inputs: [string, 'text'][] = [['text_in', 'text']]
const outputs: [string, 'script'][] = [['shots_out', 'script']]

interface Shot {
  shot_no?: number | string
  size?: string
  movement?: string
  visual?: string
}

/** 从 config 或首个 script Take 中解析分镜列表。 */
const shots = computed<Shot[]>(() => {
  const fromConfig = props.node.config?.shots
  if (Array.isArray(fromConfig)) return fromConfig as Shot[]

  const takes = props.node.takes ?? []
  const scriptTake = takes.find((take) => take.media_type === 'script')
  if (!scriptTake) return []

  const fromMeta = (scriptTake.meta as { shots?: unknown })?.shots
  if (Array.isArray(fromMeta)) return fromMeta as Shot[]

  if (scriptTake.content_text) {
    try {
      const parsed = JSON.parse(scriptTake.content_text)
      if (Array.isArray(parsed)) return parsed as Shot[]
    } catch {
      return []
    }
  }
  return []
})

const storyIdea = computed(() => String(props.node.config?.story ?? props.node.config?.prompt ?? ''))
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
    <template v-if="shots.length > 0">
      <ul class="shot-list">
        <li v-for="(shot, index) in shots.slice(0, 4)" :key="index" class="shot-item">
          <span class="shot-no">{{ shot.shot_no ?? index + 1 }}</span>
          <span class="shot-size">{{ shot.size ?? '中景' }}</span>
          <span class="shot-visual">{{ shot.visual ?? '—' }}</span>
        </li>
      </ul>
      <p v-if="shots.length > 4" class="more-hint">共 {{ shots.length }} 个镜头…</p>
    </template>
    <template v-else>
      <p v-if="storyIdea" class="story-idea">{{ storyIdea }}</p>
      <p v-else class="placeholder">输入故事梗概 / 小说，生成结构化分镜列表…</p>
    </template>

    <button class="expand-btn" type="button" title="一键展开到画布（M3 接入）" @click.stop="emit('expand', node)">
      ⤢ 一键展开到画布
    </button>
  </NodeShell>
</template>

<style scoped>
.shot-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.shot-item {
  display: flex;
  gap: 6px;
  align-items: center;
  padding: 3px 6px;
  font-size: 11px;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-sm);
}

.shot-no {
  flex-shrink: 0;
  width: 16px;
  font-family: var(--sd-font-mono);
  font-size: 10px;
  color: var(--sd-node-script);
  text-align: center;
}

.shot-size {
  flex-shrink: 0;
  color: var(--sd-text-tertiary);
}

.shot-visual {
  flex: 1;
  overflow: hidden;
  color: var(--sd-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.more-hint {
  margin-top: 4px;
  font-size: 10px;
  color: var(--sd-text-disabled);
}

.story-idea {
  display: -webkit-box;
  overflow: hidden;
  font-size: 12px;
  line-height: 1.6;
  color: var(--sd-text-secondary);
  -webkit-line-clamp: 5;
  -webkit-box-orient: vertical;
}

.placeholder {
  font-size: 11px;
  line-height: 1.6;
  color: var(--sd-text-disabled);
}

.expand-btn {
  width: 100%;
  padding: 5px 0;
  margin-top: 8px;
  font-size: 11px;
  color: var(--sd-node-script);
  cursor: pointer;
  background-color: var(--sd-script-soft);
  border: 1px solid var(--sd-script-border-soft);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.expand-btn:hover {
  background-color: var(--sd-script-soft-strong);
}
</style>
