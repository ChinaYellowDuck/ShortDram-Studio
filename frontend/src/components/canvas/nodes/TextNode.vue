<script setup lang="ts">
/**
 * 文本节点：Prompt / 剧情 / 旁白。
 *
 * v1.1-2 起支持 action 模式徽标（原文 / 小说转剧本 / 人物提示词 / 资产提示词 / 扩写 / 改写 / 翻译）；
 * 当为人物/资产提示词且已有结构化条目时，展示条目预览与「⤢ 一键展开生图节点」按钮。
 */
import { computed } from 'vue'

import type { CanvasNode, NodeProgress } from '@/types/canvas'
import { TEXT_ACTION_LABELS, type ExtractedPromptItem } from '@/types/text'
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
  expandPrompts: [node: CanvasNode, registerAssets?: boolean]
}>()

const text = computed(() => {
  const raw = props.node.config?.text ?? props.node.config?.prompt ?? ''
  return String(raw)
})

const action = computed(() => String(props.node.config?.action ?? 'expand'))
const actionLabel = computed(() => TEXT_ACTION_LABELS[action.value] ?? '扩写')
const isExtraction = computed(
  () => action.value === 'extract_characters' || action.value === 'extract_assets',
)

const extractedItems = computed<ExtractedPromptItem[]>(() => {
  const raw = props.node.config?.extracted_items
  return Array.isArray(raw) ? (raw as ExtractedPromptItem[]) : []
})

/** 预览最多 4 条，避免节点过高 */
const previewItems = computed(() => extractedItems.value.slice(0, 4))
const extraCount = computed(() => Math.max(0, extractedItems.value.length - previewItems.value.length))

const inputs: [string, 'text'][] = [['text_in', 'text']]
const outputs: [string, 'text'][] = [['text_out', 'text']]

function onExpand() {
  emit('expandPrompts', props.node, false)
}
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
    <div class="text-meta">
      <span class="mode-badge" :class="{ 'is-extract': isExtraction }">{{ actionLabel }}</span>
      <span v-if="isExtraction && extractedItems.length > 0" class="item-count">
        {{ extractedItems.length }} 项
      </span>
    </div>

    <template v-if="isExtraction && extractedItems.length > 0">
      <ul class="item-list">
        <li v-for="(item, index) in previewItems" :key="`${item.name}-${index}`" class="item-row">
          <span class="item-name">{{ item.name }}</span>
          <span class="item-type">{{ item.asset_type }}</span>
        </li>
      </ul>
      <p v-if="extraCount > 0" class="item-more">还有 {{ extraCount }} 项…</p>

      <button class="expand-btn" type="button" @click.stop="onExpand">
        ⤢ 一键展开生图节点
      </button>
    </template>

    <p v-else-if="text" class="text-content">{{ text }}</p>
    <p v-else class="placeholder">点击右侧抽屉输入 Prompt / 剧情 / 旁白…</p>
  </NodeShell>
</template>

<style scoped>
.text-meta {
  display: flex;
  gap: 6px;
  align-items: center;
  margin-bottom: 6px;
}

.mode-badge {
  padding: 1px 7px;
  font-size: 9px;
  color: var(--sd-text-secondary);
  background-color: var(--sd-bg-elevated);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
}

.mode-badge.is-extract {
  color: var(--sd-accent);
  background-color: var(--sd-accent-soft);
  border-color: var(--sd-accent-border);
}

.item-count {
  font-family: var(--sd-font-mono);
  font-size: 9px;
  color: var(--sd-text-tertiary);
}

.item-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.item-row {
  display: flex;
  gap: 6px;
  align-items: center;
  justify-content: space-between;
  padding: 3px 6px;
  font-size: 10px;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-sm);
}

.item-name {
  overflow: hidden;
  color: var(--sd-text-primary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-type {
  flex-shrink: 0;
  font-family: var(--sd-font-mono);
  font-size: 9px;
  color: var(--sd-text-tertiary);
}

.item-more {
  margin-top: 2px;
  font-size: 9px;
  color: var(--sd-text-disabled);
}

.expand-btn {
  width: 100%;
  padding: 4px 0;
  margin-top: 6px;
  font-size: 10px;
  color: var(--sd-primary-hover);
  cursor: pointer;
  background-color: var(--sd-primary-soft);
  border: 1px solid var(--sd-primary-border);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.expand-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft-strong);
}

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
