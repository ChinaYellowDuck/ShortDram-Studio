<script setup lang="ts">
/**
 * 资产卡片：缩略图 / 音频试听、类型色标、作用域角标、悬浮操作。
 *
 * `draggable` 会在 dragstart 写入 `application/x-shortdram-asset` 载荷，
 * 画布通过该 MIME 识别并转换为画布坐标。
 */
import { computed } from 'vue'

import type { Asset } from '@/types/asset'
import { ASSET_TYPE_LABELS } from '@/types/asset'
import { ASSET_DRAG_MIME } from './assetDrag'

const props = defineProps<{
  asset: Asset
  /** 画布模式：显示「放入画布」按钮 */
  showCanvasAction?: boolean
}>()

const emit = defineEmits<{
  place: [asset: Asset]
  edit: [asset: Asset]
  remove: [asset: Asset]
}>()

const isAudio = computed(() => props.asset.asset_type === 'audio')
const isGlobal = computed(() => props.asset.project_id === null)
const typeLabel = computed(
  () => ASSET_TYPE_LABELS[props.asset.asset_type as keyof typeof ASSET_TYPE_LABELS] ?? '资产',
)
const typeColor = computed(() => {
  const map: Record<string, string> = {
    character: 'var(--sd-node-script)',
    scene: 'var(--sd-node-image)',
    prop: 'var(--sd-node-audio)',
    audio: 'var(--sd-node-video)',
  }
  return map[props.asset.asset_type] ?? 'var(--sd-text-tertiary)'
})

const anchorPreview = computed(() => {
  const anchor = props.asset.visual_anchor
  if (!anchor) return ''
  return anchor.length > 42 ? `${anchor.slice(0, 42)}…` : anchor
})

function onDragStart(event: DragEvent) {
  if (!event.dataTransfer) return
  const payload = JSON.stringify({
    assetId: props.asset.id,
    assetType: props.asset.asset_type,
    name: props.asset.name,
    fileUrl: props.asset.file_url,
  })
  event.dataTransfer.setData(ASSET_DRAG_MIME, payload)
  // 兜底：部分浏览器会拒绝自定义 MIME，同时写纯文本
  event.dataTransfer.setData('text/plain', props.asset.id)
  event.dataTransfer.effectAllowed = 'copy'
}
</script>

<template>
  <article
    class="asset-card"
    draggable="true"
    :title="`${props.asset.name}（拖到画布即可放入）`"
    @dragstart="onDragStart"
  >
    <div class="thumb" :class="{ 'is-audio': isAudio }">
      <img
        v-if="!isAudio && props.asset.file_url"
        :src="props.asset.file_url"
        :alt="props.asset.name"
        class="thumb-img"
        loading="lazy"
      />
      <span v-else-if="isAudio" class="thumb-icon">♪</span>
      <span v-else class="thumb-icon">{{ typeLabel.slice(0, 1) }}</span>

      <span class="scope-badge" :class="{ 'is-global': isGlobal }">
        {{ isGlobal ? '全局' : '项目' }}
      </span>
      <span class="type-badge" :style="{ color: typeColor, borderColor: typeColor }">
        {{ typeLabel }}
      </span>
    </div>

    <div class="body">
      <h4 class="name" :title="props.asset.name">{{ props.asset.name }}</h4>

      <audio
        v-if="isAudio && props.asset.file_url"
        :src="props.asset.file_url"
        class="audio-mini"
        controls
        preload="none"
      />

      <p v-else-if="anchorPreview" class="anchor" :title="props.asset.visual_anchor ?? ''">
        {{ anchorPreview }}
      </p>
      <p v-else class="anchor is-empty">未设置视觉锚点</p>

      <div class="actions">
        <button
          v-if="props.showCanvasAction"
          class="action-btn is-primary"
          type="button"
          title="放入当前画布"
          @click.stop="emit('place', props.asset)"
        >
          + 放入画布
        </button>
        <button class="action-btn" type="button" title="编辑资产" @click.stop="emit('edit', props.asset)">
          ✎
        </button>
        <button
          class="action-btn is-danger"
          type="button"
          title="删除资产"
          @click.stop="emit('remove', props.asset)"
        >
          ✕
        </button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.asset-card {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  cursor: grab;
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-md);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.asset-card:hover {
  border-color: var(--sd-primary-border-md);
  box-shadow: var(--sd-shadow-sm);
}

.asset-card:active {
  cursor: grabbing;
}

.thumb {
  position: relative;
  display: grid;
  place-items: center;
  aspect-ratio: 16 / 10;
  overflow: hidden;
  background: linear-gradient(135deg, var(--sd-bg-elevated), var(--sd-bg-panel));
}

.thumb.is-audio {
  aspect-ratio: 16 / 7;
}

.thumb-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.thumb-icon {
  font-size: 22px;
  color: var(--sd-text-disabled);
}

.scope-badge {
  position: absolute;
  top: 5px;
  left: 5px;
  padding: 1px 6px;
  font-size: 9px;
  color: var(--sd-badge-text);
  background-color: var(--sd-badge-glass);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
}

.scope-badge.is-global {
  color: var(--sd-badge-text);
  border-color: var(--sd-accent-border);
}

.type-badge {
  position: absolute;
  right: 5px;
  bottom: 5px;
  padding: 1px 6px;
  font-size: 9px;
  background-color: var(--sd-badge-glass-strong);
  border: 1px solid currentColor;
  border-radius: var(--sd-radius-full);
}

.body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  padding: 6px 8px 8px;
}

.name {
  overflow: hidden;
  font-size: 11px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.anchor {
  display: -webkit-box;
  min-height: 14px;
  overflow: hidden;
  font-size: 9px;
  line-height: 1.45;
  color: var(--sd-text-tertiary);
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.anchor.is-empty {
  color: var(--sd-text-disabled);
}

.audio-mini {
  width: 100%;
  height: 24px;
}

.actions {
  display: flex;
  gap: 4px;
  margin-top: auto;
  padding-top: 5px;
  border-top: 1px solid var(--sd-border-subtle);
}

.action-btn {
  display: grid;
  place-items: center;
  min-width: 20px;
  height: 19px;
  padding: 0 5px;
  font-size: 9px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.action-btn:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-border-strong);
}

.action-btn.is-primary {
  flex: 1;
  color: var(--sd-primary-hover);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border);
}

.action-btn.is-primary:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft-strong);
}

.action-btn.is-danger:hover {
  color: var(--sd-danger);
  border-color: var(--sd-danger-border-soft);
}
</style>
