<script setup lang="ts">
/** 项目大厅卡片：封面 / 名称 / 统计 / 悬浮操作。 */
import { computed, ref } from 'vue'

import { NODE_TYPE_COLORS } from '@/types/canvas'
import type { ProjectListItem } from '@/types/project'

const props = defineProps<{
  project: ProjectListItem
}>()

const emit = defineEmits<{
  open: [project: ProjectListItem]
  rename: [project: ProjectListItem]
  remove: [project: ProjectListItem]
}>()

const hovering = ref(false)

const updatedLabel = computed(() => {
  const date = new Date(props.project.updated_at)
  if (Number.isNaN(date.getTime())) return ''
  const diffMs = Date.now() - date.getTime()
  const minutes = Math.floor(diffMs / 60000)
  if (minutes < 1) return '刚刚编辑'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days} 天前`
  return date.toLocaleDateString('zh-CN')
})

/** 封面占位：按项目名生成稳定的渐变背景，保持深色高级感。 */
const coverGradient = computed(() => {
  let hash = 0
  for (const char of props.project.name) {
    hash = (hash * 31 + char.charCodeAt(0)) % 360
  }
  return `linear-gradient(135deg, hsl(${hash} 62% 26%) 0%, hsl(${(hash + 48) % 360} 55% 14%) 100%)`
})

const stats = computed(() => [
  { label: '节点', value: props.project.node_count, color: NODE_TYPE_COLORS.text },
  { label: '连线', value: props.project.edge_count, color: NODE_TYPE_COLORS.image },
  { label: '资产', value: props.project.asset_count, color: NODE_TYPE_COLORS.audio },
])

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    emit('open', props.project)
  }
}
</script>

<template>
  <article
    class="project-card"
    :class="{ 'is-hovering': hovering }"
    role="button"
    tabindex="0"
    @click="emit('open', project)"
    @keydown="onKeydown"
    @mouseenter="hovering = true"
    @mouseleave="hovering = false"
  >
    <div class="cover" :style="{ background: coverGradient }">
      <img v-if="project.cover_url" :src="project.cover_url" :alt="project.name" class="cover-img" />
      <span class="type-badge">无限画布</span>
      <div class="card-actions">
        <button
          class="action-btn"
          type="button"
          title="重命名"
          @click.stop="emit('rename', project)"
        >
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M12 20h9" stroke-linecap="round" />
            <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" stroke-linejoin="round" />
          </svg>
        </button>
        <button
          class="action-btn is-danger"
          type="button"
          title="删除项目"
          @click.stop="emit('remove', project)"
        >
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
      </div>
    </div>

    <div class="body">
      <h3 class="title" :title="project.name">{{ project.name }}</h3>
      <p class="desc" :title="project.description ?? ''">
        {{ project.description || '暂无描述' }}
      </p>

      <div class="stats">
        <span v-for="item in stats" :key="item.label" class="stat">
          <i class="stat-dot" :style="{ backgroundColor: item.color }" />
          <span class="stat-value">{{ item.value }}</span>
          <span class="stat-label">{{ item.label }}</span>
        </span>
      </div>

      <div class="footer">
        <span class="time">{{ updatedLabel }}</span>
        <span class="open-hint">进入画布 →</span>
      </div>
    </div>
  </article>
</template>

<style scoped>
.project-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  cursor: pointer;
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-lg);
  transition: all var(--sd-duration-base) var(--sd-ease);
}

.project-card:hover,
.project-card:focus-visible {
  border-color: rgba(124, 92, 255, 0.45);
  box-shadow: var(--sd-shadow-md), 0 0 0 1px rgba(124, 92, 255, 0.2);
  transform: translateY(-2px);
}

.cover {
  position: relative;
  aspect-ratio: 16 / 9;
  overflow: hidden;
  background-color: var(--sd-bg-elevated);
}

.cover-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

/* 画布网格纹理，暗示无限画布 */
.cover::after {
  position: absolute;
  inset: 0;
  content: '';
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.06) 1px, transparent 1px);
  background-size: 18px 18px;
  opacity: 0.7;
}

.type-badge {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 1;
  padding: 2px 8px;
  font-size: 11px;
  color: var(--sd-text-secondary);
  background-color: rgba(7, 8, 12, 0.6);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-full);
  backdrop-filter: blur(6px);
}

.card-actions {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 2;
  display: flex;
  gap: 6px;
  opacity: 0;
  transition: opacity var(--sd-duration-fast) var(--sd-ease);
}

.project-card:hover .card-actions,
.project-card:focus-within .card-actions {
  opacity: 1;
}

.action-btn {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background-color: rgba(7, 8, 12, 0.72);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-sm);
  backdrop-filter: blur(6px);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.action-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
  border-color: var(--sd-border-strong);
}

.action-btn.is-danger:hover {
  color: var(--sd-danger);
  border-color: rgba(248, 113, 113, 0.5);
}

.body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 6px;
  padding: var(--sd-space-3) var(--sd-space-4) var(--sd-space-4);
}

.title {
  overflow: hidden;
  font-size: 14px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.desc {
  display: -webkit-box;
  min-height: 18px;
  overflow: hidden;
  font-size: 12px;
  color: var(--sd-text-tertiary);
  -webkit-line-clamp: 1;
  -webkit-box-orient: vertical;
}

.stats {
  display: flex;
  gap: var(--sd-space-3);
  padding-top: 2px;
}

.stat {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--sd-text-tertiary);
}

.stat-dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  opacity: 0.85;
}

.stat-value {
  font-family: var(--sd-font-mono);
  font-weight: 600;
  color: var(--sd-text-secondary);
}

.footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: var(--sd-space-2);
  margin-top: auto;
  border-top: 1px solid var(--sd-border-subtle);
}

.time {
  font-size: 11px;
  color: var(--sd-text-disabled);
}

.open-hint {
  font-size: 11px;
  color: var(--sd-primary-hover);
  opacity: 0;
  transition: opacity var(--sd-duration-fast) var(--sd-ease);
}

.project-card:hover .open-hint {
  opacity: 1;
}
</style>
