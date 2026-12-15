<script setup lang="ts">
/** 导出抽屉里的预览 + 下载区块。 */
import { formatBytes } from '@/types/export'

const props = defineProps<{
  previewUrl: string | null
  previewKind: 'video' | 'audio'
  activePreview: string | null
  downloadUrl: string | null
  downloadLabel: string
  downloadSize: number
}>()
</script>

<template>
  <section class="panel">
    <header class="panel-head">
      <span class="panel-title">粗剪预览</span>
      <span v-if="props.activePreview" class="panel-hint">点击轨道条目切换预览</span>
    </header>
    <div class="preview-box">
      <video
        v-if="props.previewUrl && props.previewKind === 'video'"
        :key="props.previewUrl"
        :src="props.previewUrl"
        class="preview-media"
        controls
        playsinline
      />
      <audio
        v-else-if="props.previewUrl && props.previewKind === 'audio'"
        :key="props.previewUrl"
        :src="props.previewUrl"
        class="preview-audio"
        controls
      />
      <p v-else class="preview-empty">选中下方任一素材即可预览</p>
    </div>
  </section>

  <section v-if="props.downloadUrl" class="panel download-panel">
    <div class="download-info">
      <span class="download-title">{{ props.downloadLabel }} 已就绪</span>
      <span class="download-size sd-mono">{{ formatBytes(props.downloadSize) }}</span>
    </div>
    <a
      :href="props.downloadUrl"
      class="download-link"
      target="_blank"
      rel="noopener"
      download
    >
      ⬇ 点击下载
    </a>
  </section>
</template>

<style scoped>
.panel {
  padding: var(--sd-space-3);
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-md);
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: var(--sd-space-2);
}

.panel-title {
  font-size: 11px;
  font-weight: 600;
  color: var(--sd-text-secondary);
}

.panel-hint {
  font-size: 10px;
  color: var(--sd-text-tertiary);
}

.preview-box {
  display: grid;
  place-items: center;
  min-height: 160px;
  overflow: hidden;
  background-color: var(--sd-video-poster-bg);
  border-radius: var(--sd-radius-sm);
}

.preview-media {
  width: 100%;
  max-height: 240px;
  object-fit: contain;
}

.preview-audio {
  width: 90%;
}

.preview-empty {
  font-size: 11px;
  color: var(--sd-text-disabled);
}

.download-panel {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sd-space-3);
  background-color: var(--sd-success-soft);
  border-color: var(--sd-success-border-soft);
}

.download-info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.download-title {
  font-size: 11px;
  color: var(--sd-success);
}

.download-size {
  font-size: 10px;
  color: var(--sd-text-tertiary);
}

.download-link {
  flex-shrink: 0;
  padding: 5px 12px;
  font-size: 11px;
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-elevated);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.download-link:hover {
  border-color: var(--sd-success);
  color: var(--sd-success);
}
</style>
