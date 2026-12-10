<script setup lang="ts">
/** 分组节点：容器框（Ctrl+G 打组），可折叠、重命名、批量运行组内节点。 */
import { computed } from 'vue'

import type { CanvasNode } from '@/types/canvas'
import NodeShell from './NodeShell.vue'

const props = defineProps<{
  node: CanvasNode
  selected?: boolean
  /** 组内子节点数量 */
  childCount?: number
}>()

const emit = defineEmits<{
  run: [node: CanvasNode]
  duplicate: [node: CanvasNode]
  remove: [node: CanvasNode]
  collapse: [node: CanvasNode]
  ungroup: [node: CanvasNode]
}>()

const collapsed = computed(() => Boolean(props.node.collapsed))
const childLabel = computed(() => `${props.childCount ?? 0} 个节点`)
</script>

<template>
  <NodeShell :node="node" :selected="selected" :inputs="[]" :outputs="[]">
    <div class="group-body" :class="{ 'is-collapsed': collapsed }">
      <div class="group-meta">
        <span class="group-count">{{ childLabel }}</span>
        <div class="group-actions">
          <button
            class="group-btn"
            type="button"
            :title="collapsed ? '展开组' : '折叠组'"
            @click.stop="emit('collapse', node)"
          >
            {{ collapsed ? '▸' : '▾' }}
          </button>
          <button class="group-btn" type="button" title="批量运行组内节点（M3）" @click.stop="emit('run', node)">
            ▶
          </button>
          <button class="group-btn" type="button" title="解组" @click.stop="emit('ungroup', node)">
            ⊟
          </button>
          <button class="group-btn is-danger" type="button" title="删除分组" @click.stop="emit('remove', node)">
            ✕
          </button>
        </div>
      </div>
      <p v-if="!collapsed" class="group-hint">
        拖拽节点进入此区域即可加入分组 · Ctrl+G 快速打组
      </p>
    </div>
  </NodeShell>
</template>

<style scoped>
.group-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-height: 120px;
  padding: 2px;
}

.group-body.is-collapsed {
  min-height: 0;
}

.group-meta {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: space-between;
}

.group-count {
  padding: 1px 8px;
  font-family: var(--sd-font-mono);
  font-size: 10px;
  color: var(--sd-text-secondary);
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-full);
}

.group-actions {
  display: flex;
  gap: 2px;
}

.group-btn {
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

.group-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.group-btn.is-danger:hover {
  color: var(--sd-danger);
}

.group-hint {
  padding: 8px;
  font-size: 10px;
  color: var(--sd-text-disabled);
  text-align: center;
  border: 1px dashed var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
}
</style>
