<script setup lang="ts">
/** 节点运行进度条：显示阶段文案 + 百分比 + 取消按钮。 */
import type { JobStatus } from '@/types/job'
import { JOB_STATUS_LABELS } from '@/types/job'

const props = defineProps<{
  status: JobStatus
  progress: number
  stage?: string
  error?: string | null
}>()

const emit = defineEmits<{ cancel: [] }>()

function statusClass(): string {
  if (props.status === 'failed') return 'is-failed'
  if (props.status === 'success') return 'is-success'
  if (props.status === 'cancelled') return 'is-cancelled'
  return 'is-running'
}
</script>

<template>
  <div class="run-progress" :class="statusClass()">
    <div class="progress-head">
      <span class="progress-label">
        {{ JOB_STATUS_LABELS[status] }}
        <template v-if="stage"> · {{ stage }}</template>
      </span>
      <span class="progress-value sd-mono">{{ Math.round(progress) }}%</span>
      <button
        v-if="status === 'pending' || status === 'running'"
        class="cancel-btn"
        type="button"
        title="取消任务"
        @click.stop="emit('cancel')"
      >
        ✕
      </button>
    </div>

    <div class="progress-track">
      <div class="progress-fill" :style="{ width: `${Math.min(100, Math.max(2, progress))}%` }" />
    </div>

    <p v-if="error" class="progress-error" :title="error">{{ error }}</p>
  </div>
</template>

<style scoped>
.run-progress {
  padding: 6px 8px;
  margin-top: 6px;
  background-color: var(--sd-bg-elevated);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
}

.run-progress.is-failed {
  border-color: var(--sd-danger-border-soft);
  background-color: var(--sd-danger-soft);
}

.run-progress.is-success {
  border-color: var(--sd-success-border-soft);
  background-color: var(--sd-success-soft);
}

.progress-head {
  display: flex;
  gap: 6px;
  align-items: center;
  margin-bottom: 4px;
}

.progress-label {
  flex: 1;
  overflow: hidden;
  font-size: 10px;
  color: var(--sd-text-secondary);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.progress-value {
  font-size: 10px;
  color: var(--sd-text-tertiary);
}

.cancel-btn {
  display: grid;
  place-items: center;
  width: 14px;
  height: 14px;
  font-size: 9px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: none;
  border-radius: var(--sd-radius-sm);
}

.cancel-btn:hover {
  color: var(--sd-danger);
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

.is-failed .progress-fill {
  background: var(--sd-danger);
}

.is-success .progress-fill {
  background: var(--sd-success);
}

.progress-error {
  margin-top: 4px;
  overflow: hidden;
  font-size: 10px;
  color: var(--sd-danger);
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
