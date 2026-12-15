<script setup lang="ts">
/** 导出抽屉内的可拖拽轨道列表（视频轨 / 音频轨共用）。 */
import type { TrackItem } from '@/types/export'
import { formatDuration } from '@/types/export'

const props = defineProps<{
  kind: 'video' | 'audio'
  items: TrackItem[]
  dragKey: string | null
  overKey: string | null
  activeKey: string | null
}>()

const emit = defineEmits<{
  dragStart: [item: TrackItem]
  dragOver: [item: TrackItem]
  dragEnd: []
  drop: [item: TrackItem]
  move: [index: number, delta: -1 | 1]
  remove: [key: string]
  preview: [item: TrackItem]
}>()

function onDragStart(event: DragEvent, item: TrackItem) {
  event.dataTransfer?.setData('text/plain', item.trackKey)
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
  emit('dragStart', item)
}
</script>

<template>
  <div class="track-list">
    <p v-if="items.length === 0" class="empty-hint">
      {{ kind === 'video' ? '画布中还没有视频产物，运行视频节点后会出现在这里' : '暂无音频产物' }}
    </p>

    <div
      v-for="(item, index) in items"
      :key="item.trackKey"
      class="track-row"
      :class="{
        'is-dragging': dragKey === item.trackKey,
        'is-over': overKey === item.trackKey && dragKey !== item.trackKey,
        'is-active': activeKey === item.trackKey,
      }"
      draggable="true"
      @dragstart="onDragStart($event, item)"
      @dragover.prevent="emit('dragOver', item)"
      @dragend="emit('dragEnd')"
      @drop.prevent="emit('drop', item)"
      @click="emit('preview', item)"
    >
      <span class="handle" title="拖拽排序">⠿</span>
      <span class="order">{{ index + 1 }}</span>

      <div class="thumb" :class="`is-${kind}`">
        <span v-if="kind === 'video'">🎬</span>
        <span v-else>♪</span>
      </div>

      <div class="meta">
        <p class="row-title" :title="item.title">{{ item.title }}</p>
        <p class="row-sub">
          <span class="sd-mono">{{ formatDuration(item.duration_ms) }}</span>
          <span class="node-kind">{{ kind === 'video' ? '视频' : '音频' }}</span>
        </p>
      </div>

      <div class="row-actions">
        <button
          class="mini-btn"
          type="button"
          :disabled="index === 0"
          title="上移"
          @click.stop="emit('move', index, -1)"
        >
          ↑
        </button>
        <button
          class="mini-btn"
          type="button"
          :disabled="index === items.length - 1"
          title="下移"
          @click.stop="emit('move', index, 1)"
        >
          ↓
        </button>
        <button
          class="mini-btn is-danger"
          type="button"
          title="从轨道移除"
          @click.stop="emit('remove', item.trackKey)"
        >
          ✕
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.track-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.empty-hint {
  padding: var(--sd-space-4) var(--sd-space-2);
  font-size: 11px;
  line-height: 1.6;
  color: var(--sd-text-disabled);
  text-align: center;
  border: 1px dashed var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
}

.track-row {
  display: flex;
  gap: 6px;
  align-items: center;
  padding: 5px 7px;
  cursor: grab;
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.track-row:hover {
  border-color: var(--sd-border-default);
}

.track-row.is-dragging {
  opacity: 0.45;
}

.track-row.is-over {
  border-color: var(--sd-primary);
  box-shadow: 0 0 0 1px var(--sd-primary);
}

.track-row.is-active {
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border);
}

.handle {
  flex-shrink: 0;
  font-size: 11px;
  color: var(--sd-text-disabled);
  cursor: grab;
}

.order {
  flex-shrink: 0;
  width: 14px;
  font-family: var(--sd-font-mono);
  font-size: 10px;
  color: var(--sd-text-tertiary);
  text-align: center;
}

.thumb {
  display: grid;
  flex-shrink: 0;
  place-items: center;
  width: 26px;
  height: 26px;
  font-size: 12px;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-sm);
}

.thumb.is-video {
  border: 1px solid var(--sd-video-border-soft);
}

.thumb.is-audio {
  border: 1px solid var(--sd-audio-border-soft);
}

.meta {
  flex: 1;
  min-width: 0;
}

.row-title {
  overflow: hidden;
  font-size: 11px;
  color: var(--sd-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.row-sub {
  display: flex;
  gap: 6px;
  font-size: 9px;
  color: var(--sd-text-disabled);
}

.node-kind {
  color: var(--sd-text-tertiary);
}

.row-actions {
  display: flex;
  gap: 2px;
  flex-shrink: 0;
}

.mini-btn {
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  font-size: 9px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: none;
  border-radius: var(--sd-radius-sm);
}

.mini-btn:hover:not(:disabled) {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.mini-btn:disabled {
  color: var(--sd-text-disabled);
  cursor: not-allowed;
}

.mini-btn.is-danger:hover {
  color: var(--sd-danger);
}
</style>
