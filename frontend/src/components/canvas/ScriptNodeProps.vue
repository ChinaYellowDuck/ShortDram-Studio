<script setup lang="ts">
/** 脚本节点属性面板（v1.1-2补齐）：shot_count 与 style 参数编辑。 */
import { computed } from 'vue'

const props = defineProps<{
  config: Record<string, unknown>
  running?: boolean
}>()

const emit = defineEmits<{
  patch: [changes: Record<string, unknown>]
}>()

const shotCount = computed(() => Number(props.config.shot_count ?? 4))
const style = computed(() => String(props.config.style ?? '悬疑反转短剧'))
const hasShots = computed(() => {
  const shots = props.config.shots
  return Array.isArray(shots) && shots.length > 0
})
const shotTotal = computed(() => {
  const shots = props.config.shots
  return Array.isArray(shots) ? shots.length : 0
})

function onShotCountChange(value: number | undefined) {
  emit('patch', { shot_count: Math.max(1, Math.min(20, value ?? 4)) })
}

function onStyleChange(event: Event) {
  emit('patch', { style: (event.target as HTMLInputElement).value.trim() || '悬疑反转短剧' })
}
</script>

<template>
  <div class="script-props">
    <label class="field">
      <span class="field-label">分镜数量（1-20）</span>
      <el-input-number
        :model-value="shotCount"
        :min="1"
        :max="20"
        size="small"
        style="width: 100%"
        @change="onShotCountChange"
      />
    </label>

    <label class="field">
      <span class="field-label">题材风格</span>
      <el-input
        :model-value="style"
        size="small"
        placeholder="悬疑反转短剧 / 都市甜宠 / 古装权谋"
        @change="onStyleChange"
      />
    </label>

    <p class="shot-line">
      <span v-if="hasShots">已生成 {{ shotTotal }} 个分镜，可一键展开到画布</span>
      <span v-else class="is-empty">尚未生成分镜：先运行该节点</span>
    </p>
  </div>
</template>

<style scoped>
.script-props {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.field {
  display: block;
}

.field-label {
  display: block;
  margin-bottom: 4px;
  font-size: 11px;
  color: var(--sd-text-tertiary);
}

.shot-line {
  margin: 0;
  font-size: 11px;
  color: var(--sd-text-secondary);
}

.shot-line .is-empty {
  color: var(--sd-text-disabled);
}
</style>
