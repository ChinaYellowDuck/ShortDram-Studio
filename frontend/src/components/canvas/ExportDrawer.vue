<script setup lang="ts">
/**
 * 导出成片抽屉：自动列出画布视频/音频产物 → 拖拽排序 → 粗剪预览 → 异步导出。
 *
 * 展示层拆分：
 * - ExportTrackList：单条轨道的可拖拽列表；
 * - ExportPreviewPanel：预览播放器 + 下载入口；
 * - ExportSettingsPanel：画幅/字幕/草稿名 + 导出按钮与进度。
 */
import { ElMessage } from 'element-plus'
import { computed, ref, watch } from 'vue'

import exportsApi from '@/api/exports'
import { useExportTracks } from '@/composables/useExportTracks'
import { useJobPolling } from '@/composables/useJobPolling'
import { useCanvasStore } from '@/stores/canvas'
import type { ExportAspect, TrackItem } from '@/types/export'
import { formatDuration } from '@/types/export'
import ExportPreviewPanel from './ExportPreviewPanel.vue'
import ExportSettingsPanel from './ExportSettingsPanel.vue'
import ExportTrackList from './ExportTrackList.vue'

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const store = useCanvasStore()
const polling = useJobPolling()

const video = useExportTracks('video')
const audio = useExportTracks('audio')

const loading = ref(false)
const exporting = ref(false)
const aspect = ref<ExportAspect>('9:16')
const burnSubtitles = ref(true)
const draftName = ref('ShortDram 草稿')
const activePreview = ref<string | null>(null)
const previewUrl = ref<string | null>(null)
const previewKind = ref<'video' | 'audio'>('video')
const downloadUrl = ref<string | null>(null)
const downloadLabel = ref('')
const downloadSize = ref(0)

const jobState = ref({ running: false, progress: 0, stage: '', error: '' })

const videoDuration = computed(() => formatDuration(video.totalDurationMs.value))
const audioDuration = computed(() => formatDuration(audio.totalDurationMs.value))
const canExport = computed(() => video.items.value.length > 0 || audio.items.value.length > 0)

async function loadCandidates() {
  if (!store.projectId) return
  loading.value = true
  try {
    const data = await exportsApi.candidates(store.projectId)
    video.reset(data.videos)
    audio.reset(data.audios)
    if (data.videos.length === 0 && data.audios.length === 0) {
      ElMessage.info('画布中还没有视频或音频产物，请先运行相关节点')
    }
  } catch {
    // 拦截器已提示
  } finally {
    loading.value = false
  }
}

function preview(item: TrackItem) {
  activePreview.value = item.trackKey
  previewUrl.value = item.file_url
  previewKind.value = item.node_type === 'audio' ? 'audio' : 'video'
}

function resetDownload() {
  downloadUrl.value = null
  downloadLabel.value = ''
  downloadSize.value = 0
}

async function exportMp4() {
  if (!store.projectId || !canExport.value) {
    ElMessage.warning('请先加入至少一个素材')
    return
  }
  exporting.value = true
  resetDownload()
  try {
    const job = await exportsApi.exportMp4(store.projectId, {
      aspect_ratio: aspect.value,
      video_node_ids: video.nodeIds(),
      audio_node_ids: audio.nodeIds(),
      burn_subtitles: burnSubtitles.value,
    })

    jobState.value = { running: true, progress: 0, stage: '排队中', error: '' }
    polling.start('export:mp4', job, {
      onUpdate: (latest) => {
        jobState.value.progress = latest.progress
        jobState.value.stage =
          typeof latest.result?.stage === 'string' ? String(latest.result.stage) : '导出中'
      },
      onFinish: (latest) => {
        jobState.value.running = false
        if (latest.status === 'success') {
          const url = latest.result?.file_url as string | undefined
          const size = (latest.result?.size_bytes as number | undefined) ?? 0
          if (url) {
            downloadUrl.value = url
            downloadLabel.value = 'MP4 成片'
            downloadSize.value = size
          }
          ElMessage.success('成片导出完成，可点击下载')
        } else if (latest.status === 'failed') {
          jobState.value.error = latest.error_message ?? '导出失败'
          ElMessage.error(`导出失败：${latest.error_message ?? '未知错误'}`)
        }
      },
    })
  } catch {
    // 拦截器已提示
  } finally {
    exporting.value = false
  }
}

async function exportJianying() {
  if (!store.projectId || !canExport.value) {
    ElMessage.warning('请先加入至少一个素材')
    return
  }
  exporting.value = true
  resetDownload()
  try {
    const result = await exportsApi.exportJianying(store.projectId, {
      aspect_ratio: aspect.value,
      video_node_ids: video.nodeIds(),
      audio_node_ids: audio.nodeIds(),
      burn_subtitles: burnSubtitles.value,
      draft_name: draftName.value || 'ShortDram 草稿',
    })
    downloadUrl.value = result.file_url
    downloadLabel.value = '剪映草稿 ZIP'
    downloadSize.value = result.size_bytes
    ElMessage.success('剪映草稿已生成，可点击下载')
  } catch {
    // 拦截器已提示
  } finally {
    exporting.value = false
  }
}

async function cancelExport() {
  await polling.cancel('export:mp4')
  jobState.value.running = false
  ElMessage.info('已请求取消导出')
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) void loadCandidates()
  },
)
</script>

<template>
  <el-drawer v-model="visible" title="导出成片" size="520px" :with-header="true">
    <div class="export-drawer">
      <el-skeleton v-if="loading" :rows="6" animated />

      <template v-else>
        <ExportPreviewPanel
          :preview-url="previewUrl"
          :preview-kind="previewKind"
          :active-preview="activePreview"
          :download-url="downloadUrl"
          :download-label="downloadLabel"
          :download-size="downloadSize"
        />

        <section class="panel">
          <header class="panel-head">
            <span class="panel-title">视频轨</span>
            <span class="panel-meta">
              {{ video.items.value.length }} 段 · {{ videoDuration }}
            </span>
          </header>
          <ExportTrackList
            kind="video"
            :items="video.items.value"
            :drag-key="video.drag.value.key"
            :over-key="video.drag.value.overKey"
            :active-key="activePreview"
            @drag-start="video.onDragStart"
            @drag-over="video.onDragOver"
            @drag-end="video.onDragEnd"
            @drop="video.onDrop"
            @move="video.move"
            @remove="video.remove"
            @preview="preview"
          />
        </section>

        <section class="panel">
          <header class="panel-head">
            <span class="panel-title">音频轨</span>
            <span class="panel-meta">
              {{ audio.items.value.length }} 段 · {{ audioDuration }}
            </span>
          </header>
          <ExportTrackList
            kind="audio"
            :items="audio.items.value"
            :drag-key="audio.drag.value.key"
            :over-key="audio.drag.value.overKey"
            :active-key="activePreview"
            @drag-start="audio.onDragStart"
            @drag-over="audio.onDragOver"
            @drag-end="audio.onDragEnd"
            @drop="audio.onDrop"
            @move="audio.move"
            @remove="audio.remove"
            @preview="preview"
          />
        </section>

        <ExportSettingsPanel
          v-model:model-aspect="aspect"
          v-model:model-draft-name="draftName"
          v-model:model-burn-subtitles="burnSubtitles"
          :can-export="canExport"
          :exporting="exporting"
          :job-running="jobState.running"
          :job-progress="jobState.progress"
          :job-stage="jobState.stage"
          :job-error="jobState.error"
          @export-mp4="exportMp4"
          @export-jianying="exportJianying"
          @cancel="cancelExport"
          @refresh="loadCandidates"
        />
      </template>
    </div>
  </el-drawer>
</template>

<style scoped>
.export-drawer {
  display: flex;
  flex-direction: column;
  gap: var(--sd-space-3);
}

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

.panel-meta {
  font-size: 10px;
  color: var(--sd-text-tertiary);
}
</style>
