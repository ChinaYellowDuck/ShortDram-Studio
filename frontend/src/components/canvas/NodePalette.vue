<script setup lang="ts">
/** 左侧节点工具栏：连按即在视口中心创建对应类型节点。 */
import type { NodeType } from '@/types/canvas'
import { NODE_TYPE_LABELS } from '@/types/canvas'

defineProps<{ compact?: boolean; assetsOpen?: boolean }>()

const emit = defineEmits<{
  add: [type: NodeType]
  group: []
  toggleAssets: []
}>()

interface PaletteItem {
  type: NodeType
  icon: string
  hint: string
}

const palette: PaletteItem[] = [
  { type: 'text', icon: 'T', hint: 'Prompt / 剧情 / 旁白' },
  { type: 'image', icon: '▣', hint: '角色三视图 / 场景参考' },
  { type: 'video', icon: '▶', hint: '首尾帧 / 图生视频' },
  { type: 'audio', icon: '♪', hint: 'TTS 配音 / BGM' },
  { type: 'script', icon: '☰', hint: '分镜脚本枢纽' },
]
</script>

<template>
  <aside class="node-palette" :class="{ 'is-compact': compact }">
    <button
      v-for="item in palette"
      :key="item.type"
      class="palette-btn"
      :style="{ '--node-color': `var(--sd-node-${item.type})` }"
      type="button"
      :title="`${NODE_TYPE_LABELS[item.type]} — ${item.hint}`"
      @click="emit('add', item.type)"
    >
      <span class="palette-icon">{{ item.icon }}</span>
      <span class="palette-label">{{ NODE_TYPE_LABELS[item.type] }}</span>
    </button>

    <span class="palette-divider" />

    <button
      class="palette-btn"
      type="button"
      title="打组选中节点（Ctrl+G）"
      @click="emit('group')"
    >
      <span class="palette-icon">⊞</span>
      <span class="palette-label">分组</span>
    </button>

    <span class="palette-divider" />

    <!-- v1.1：资产库抽屉开关 -->
    <button
      class="palette-btn is-assets"
      :class="{ 'is-active': assetsOpen }"
      type="button"
      title="打开 / 收起资产库"
      @click="emit('toggleAssets')"
    >
      <span class="palette-icon">◫</span>
      <span class="palette-label">资产</span>
    </button>
  </aside>
</template>

<style scoped>
.node-palette {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  gap: var(--sd-space-1);
  align-items: center;
  width: var(--sd-sidebar-width);
  padding: var(--sd-space-3) 0;
  background-color: var(--sd-bg-panel);
  border-right: 1px solid var(--sd-border-subtle);
}

.palette-btn {
  display: flex;
  flex-direction: column;
  gap: 2px;
  align-items: center;
  justify-content: center;
  width: 46px;
  padding: 7px 0;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--sd-radius-md);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.palette-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
  border-color: var(--sd-border-default);
}

.palette-icon {
  font-family: var(--sd-font-mono);
  font-size: 15px;
  font-weight: 700;
  color: var(--node-color, var(--sd-text-secondary));
}

.palette-label {
  font-size: 10px;
}

.palette-divider {
  width: 24px;
  height: 1px;
  margin: var(--sd-space-2) 0;
  background-color: var(--sd-border-default);
}

/* v1.1：资产库入口高亮态 */
.palette-btn.is-assets .palette-icon {
  color: var(--sd-accent);
}

.palette-btn.is-assets.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-accent-soft);
  border-color: var(--sd-accent-border-strong);
}
</style>
