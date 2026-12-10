<script setup lang="ts">
/** 导出抽屉里的设置与执行面板：画幅 / 字幕 / 草稿名 / 导出按钮 / 进度。 */
import type { ExportAspect } from '@/types/export'
import { ASPECT_LABELS } from '@/types/export'

const props = defineProps<{
  modelAspect: ExportAspect
  modelDraftName: string
  modelBurnSubtitles: boolean
  canExport: boolean
  exporting: boolean
  jobRunning: boolean
  jobProgress: number
  jobStage: string
  jobError: string
}>()

const emit = defineEmits<{
  'update:modelAspect': [value: ExportAspect]
  'update:modelDraftName': [value: string]
  'update:modelBurnSubtitles': [value: boolean]
  exportMp4: []
  exportJianying: []
  cancel: []
  refresh: []
}>()

const aspects = Object.keys(ASPECT_LABELS) as ExportAspect[]
</script>

<template>
  <section class="panel">
    <header class="panel-head">
      <span class="panel-title">导出设置</span>
      <button class="refresh-btn" type="button" @click="emit('refresh')">刷新素材</button>
    </header>

    <div class="settings">
      <label class="field">
        <span class="field-label">目标画幅</span>
        <el-select
          :model-value="props.modelAspect"
          size="small"
          style="width: 100%"
          @update:model-value="emit('update:modelAspect', $event as ExportAspect)"
        >
          <el-option
            v-for="item in aspects"
            :key="item"
            :label="ASPECT_LABELS[item]"
            :value="item"
          />
        </el-select>
      </label>

      <label class="field">
        <span class="field-label">草稿名称（剪映）</span>
        <el-input
          :model-value="props.modelDraftName"
          size="small"
          maxlength="60"
          @update:model-value="emit('update:modelDraftName', $event)"
        />
      </label>

      <el-switch
        :model-value="props.modelBurnSubtitles"
        size="small"
        active-text="烧录字幕 / 生成 SRT"
        @update:model-value="emit('update:modelBurnSubtitles', $event as boolean)"
      />
    </div>

    <div class="export-actions">
      <el-button
        type="primary"
        size="small"
        :loading="props.exporting || props.jobRunning"
        :disabled="!props.canExport"
        @click="emit('exportMp4')"
      >
        ▼ 导出 MP4
      </el-button>
      <el-button
        size="small"
        :loading="props.exporting"
        :disabled="!props.canExport"
        @click="emit('exportJianying')"
      >
        ▶ 导出剪映草稿
      </el-button>
      <el-button v-if="props.jobRunning" size="small" type="danger" plain @click="emit('cancel')">
        取消
      </el-button>
    </div>

    <div v-if="props.jobRunning || props.jobError" class="job-progress">
      <div class="progress-head">
        <span class="progress-label">{{ props.jobStage || '导出中' }}</span>
        <span class="sd-mono progress-value">{{ Math.round(props.jobProgress) }}%</span>
      </div>
      <div class="progress-track">
        <div class="progress-fill" :style="{ width: `${props.jobProgress}%` }" />
      </div>
      <p v-if="props.jobError" class="progress-error">{{ props.jobError }}</p>
    </div>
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

.refresh-btn {
  padding: 1px 7px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
}

.refresh-btn:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-border-default);
}

.settings {
  display: flex;
  flex-direction: column;
  gap: var(--sd-space-2);
}

.field {
  display: block;
}

.field-label {
  display: block;
  margin-bottom: 3px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
}

.export-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: var(--sd-space-3);
}

.job-progress {
  margin-top: var(--sd-space-3);
}

.progress-head {
  display: flex;
  justify-content: space-between;
  margin-bottom: 4px;
}

.progress-label {
  font-size: 10px;
  color: var(--sd-text-secondary);
}

.progress-value {
  font-size: 10px;
  color: var(--sd-text-tertiary);
}

.progress-track {
  height: 3px;
  overflow: hidden;
  background-color: var(--sd-bg-hover);
  border-radius: var(--sd-radius-full);
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--sd-primary), var(--sd-accent));
  border-radius: var(--sd-radius-full);
  transition: width 220ms var(--sd-ease);
}

.progress-error {
  margin-top: 4px;
  font-size: 10px;
  color: var(--sd-danger);
}
</style>
