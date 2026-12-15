<script setup lang="ts">
/** 画布顶部栏：返回、项目名、撤销/重做、抽屉开关。 */
import { computed } from 'vue'

import ThemeToggle from '@/components/common/ThemeToggle.vue'
import { useCanvasStore } from '@/stores/canvas'

const props = defineProps<{ drawerOpen: boolean }>()
const emit = defineEmits<{
  back: []
  toggleDrawer: []
  undo: []
  redo: []
  openTemplates: []
  saveAsTemplate: []
  openExport: []
}>()

const store = useCanvasStore()
const title = computed(() => store.projectName || '加载中…')
const shortId = computed(() => store.projectId?.slice(0, 8) ?? '')
</script>

<template>
  <header class="canvas-topbar">
    <button class="icon-btn" type="button" title="返回项目大厅" @click="emit('back')">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
        <path d="M19 12H5M11 18l-6-6 6-6" stroke-linecap="round" stroke-linejoin="round" />
      </svg>
    </button>

    <div class="project-title">
      <span class="title-text">{{ title }}</span>
      <span v-if="shortId" class="title-sub sd-mono">{{ shortId }}</span>
    </div>

    <div class="topbar-actions">
      <button class="ghost-btn" type="button" :disabled="!store.canUndo" title="撤销（Ctrl+Z）" @click="emit('undo')">
        撤销
      </button>
      <button class="ghost-btn" type="button" :disabled="!store.canRedo" title="重做（Ctrl+Y）" @click="emit('redo')">
        重做
      </button>
      <span class="divider" />
      <button class="ghost-btn" type="button" title="打开模板库" @click="emit('openTemplates')">
        ⊞ 模板库
      </button>
      <button class="ghost-btn" type="button" title="把当前选中分组/画布存为模板" @click="emit('saveAsTemplate')">
        存为模板
      </button>
      <span class="divider" />
      <button class="ghost-btn is-primary" type="button" title="导出成片 / 剪映草稿" @click="emit('openExport')">
        ⬇ 导出成片
      </button>
      <span class="divider" />
      <button
        class="ghost-btn"
        type="button"
        :class="{ 'is-active': props.drawerOpen }"
        @click="emit('toggleDrawer')"
      >
        {{ props.drawerOpen ? '收起抽屉' : '展开抽屉' }}
      </button>
      <ThemeToggle />
    </div>
  </header>
</template>

<style scoped>
.canvas-topbar {
  display: flex;
  flex-shrink: 0;
  gap: var(--sd-space-3);
  align-items: center;
  height: var(--sd-topbar-height);
  padding: 0 var(--sd-space-4);
  background-color: var(--sd-bg-panel);
  border-bottom: 1px solid var(--sd-border-subtle);
}

.icon-btn {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.icon-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.project-title {
  display: flex;
  gap: var(--sd-space-2);
  align-items: baseline;
}

.title-text {
  font-size: 14px;
  font-weight: 600;
}

.title-sub {
  padding: 1px 6px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-panel-raised);
  border-radius: var(--sd-radius-sm);
}

.topbar-actions {
  display: flex;
  gap: var(--sd-space-1);
  align-items: center;
  margin-left: auto;
}

.ghost-btn {
  padding: 5px 12px;
  font-size: 12px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.ghost-btn:hover:not(:disabled) {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.ghost-btn:disabled {
  color: var(--sd-text-disabled);
  cursor: not-allowed;
}

.ghost-btn.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border-soft);
}

.ghost-btn.is-primary {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border);
}

.ghost-btn.is-primary:hover {
  background-color: var(--sd-primary-soft-strong);
  border-color: var(--sd-primary);
}

.divider {
  width: 1px;
  height: 16px;
  background-color: var(--sd-border-default);
}
</style>
