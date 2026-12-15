<script setup lang="ts">
/** 多版 Takes 面板：列表、星标采用、删除、一键收录为项目资产。 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed } from 'vue'

import { assetsApi } from '@/api/assets'
import { useAssetsStore } from '@/stores/assets'
import { useCanvasStore } from '@/stores/canvas'
import type { CanvasNode, NodeTake } from '@/types/canvas'

const props = defineProps<{ node: CanvasNode }>()

const store = useCanvasStore()
const assetsStore = useAssetsStore()

const takes = computed<NodeTake[]>(() => props.node.takes ?? [])

const mediaIcons: Record<string, string> = {
  text: 'T',
  image: '▣',
  video: '▶',
  audio: '♪',
  script: '☰',
}

/** 资产类型映射：图片 -> character/scene 由用户选择，这里按媒体类型给默认值。 */
function defaultAssetType(media: string): 'character' | 'scene' | 'prop' | 'audio' {
  if (media === 'audio') return 'audio'
  if (media === 'image') return 'character'
  return 'prop'
}

async function adoptTake(take: NodeTake) {
  if (take.id === props.node.selected_take_id) return
  await store.updateNode(props.node.id, { selected_take_id: take.id })
  ElMessage.success('已切换到该版本')
}

async function collectAsAsset(take: NodeTake) {
  try {
    await assetsApi.create({
      project_id: store.projectId,
      asset_type: defaultAssetType(take.media_type),
      name: `${props.node.title || '节点'} · ${take.media_type}`,
      description: take.content_text?.slice(0, 200) ?? null,
      // v1.1：把节点自身的视觉锚点带入资产，保证后续复用一致
      visual_anchor: (props.node.config?.visual_anchor as string | undefined) ?? null,
      file_url: take.file_url,
      thumbnail_url: take.thumbnail_url,
      extra: { source_node_id: props.node.id, source_take_id: take.id },
    })
    ElMessage.success('已收录为项目资产')
    // v1.1：联动刷新画布左侧资产库，新收录的资产立即可见
    void assetsStore.fetchAssets(store.projectId ?? undefined).catch(() => undefined)
  } catch {
    // 拦截器已提示
  }
}

async function removeTake(take: NodeTake) {
  try {
    await ElMessageBox.confirm(
      `删除「${take.media_type}」该版本？此操作不可撤销。`,
      '删除 Take',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  ElMessage.info('Take 删除接口将在 M3 与执行引擎一同交付')
}

function timeLabel(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}
</script>

<template>
  <section class="takes-panel">
    <header class="panel-head">
      <span class="panel-title">多版 Takes</span>
      <span class="panel-count">{{ takes.length }}</span>
    </header>

    <p v-if="takes.length === 0" class="empty-hint">
      尚无生成产物。运行节点后将在此累积多个版本，可星标采用。
    </p>

    <ul v-else class="take-list">
      <li
        v-for="take in takes"
        :key="take.id"
        class="take-item"
        :class="{ 'is-selected': take.id === node.selected_take_id }"
      >
        <span class="take-icon">{{ mediaIcons[take.media_type] ?? '◻' }}</span>

        <div class="take-body">
          <p class="take-meta">
            <span class="take-type">{{ take.media_type }}</span>
            <span v-if="take.duration_ms" class="take-duration">
              {{ Math.round(take.duration_ms / 1000) }}s
            </span>
            <span class="take-time">{{ timeLabel(take.created_at) }}</span>
          </p>
          <p v-if="take.content_text" class="take-text">{{ take.content_text }}</p>
          <a v-else-if="take.file_url" :href="take.file_url" target="_blank" class="take-link">
            查看文件
          </a>
        </div>

        <div class="take-actions">
          <button
            class="take-btn"
            type="button"
            :title="take.id === node.selected_take_id ? '已采用' : '星标采用'"
            :disabled="take.id === node.selected_take_id"
            @click="adoptTake(take)"
          >
            {{ take.id === node.selected_take_id ? '★' : '☆' }}
          </button>
          <button
            v-if="take.file_url || take.content_text"
            class="take-btn"
            type="button"
            title="收录为项目资产"
            @click="collectAsAsset(take)"
          >
            ⊕
          </button>
          <button class="take-btn is-danger" type="button" title="删除版本" @click="removeTake(take)">
            ✕
          </button>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.takes-panel {
  padding-top: var(--sd-space-3);
  margin-top: var(--sd-space-3);
  border-top: 1px solid var(--sd-border-subtle);
}

.panel-head {
  display: flex;
  gap: 6px;
  align-items: center;
  margin-bottom: var(--sd-space-2);
}

.panel-title {
  font-size: 11px;
  font-weight: 600;
  color: var(--sd-text-secondary);
}

.panel-count {
  padding: 0 6px;
  font-family: var(--sd-font-mono);
  font-size: 10px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-full);
}

.empty-hint {
  font-size: 11px;
  line-height: 1.6;
  color: var(--sd-text-disabled);
}

.take-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.take-item {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  padding: 6px 8px;
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid transparent;
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.take-item:hover {
  border-color: var(--sd-border-default);
}

.take-item.is-selected {
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border);
}

.take-icon {
  flex-shrink: 0;
  width: 16px;
  font-family: var(--sd-font-mono);
  font-size: 11px;
  color: var(--sd-text-tertiary);
  text-align: center;
}

.take-body {
  flex: 1;
  min-width: 0;
}

.take-meta {
  display: flex;
  gap: 8px;
  font-size: 10px;
  color: var(--sd-text-disabled);
}

.take-type {
  color: var(--sd-text-secondary);
}

.take-text {
  display: -webkit-box;
  margin-top: 2px;
  overflow: hidden;
  font-size: 11px;
  line-height: 1.5;
  color: var(--sd-text-secondary);
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.take-link {
  font-size: 11px;
}

.take-actions {
  display: flex;
  gap: 2px;
}

.take-btn {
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

.take-btn:hover:not(:disabled) {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.take-btn:disabled {
  color: var(--sd-primary-hover);
  cursor: default;
}

.take-btn.is-danger:hover {
  color: var(--sd-danger);
}
</style>
