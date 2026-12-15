<script setup lang="ts">
/**
 * 文本节点属性面板（v1.1-2）：执行模式、小说文件导入、题材风格/时长、
 * 结构化条目预览与一键展开（expand-prompts + 创建资产草稿开关）。
 */
import { ElMessage } from 'element-plus'
import { computed, ref } from 'vue'

import { NOVEL_LENGTH_HINT, TEXT_ACTION_OPTIONS, type TextAction } from '@/types/text'

const props = defineProps<{
  config: Record<string, unknown>
  /** 是否正在执行（禁用按钮） */
  running?: boolean
}>()

const emit = defineEmits<{
  /** 更新若干 config 字段并落库 */
  patch: [changes: Record<string, unknown>]
  /** 一键展开生图节点；register 表示同时创建资产库草稿 */
  expandPrompts: [register: boolean]
}>()

const action = computed(() => String(props.config.action ?? 'expand') as TextAction)
const registerAssets = ref(false)
const importing = ref(false)

const textValue = computed(() => String(props.config.text ?? ''))

const charCount = computed(() => textValue.value.length)
const overLimit = computed(() => charCount.value > NOVEL_LENGTH_HINT)
const canExpand = computed(() => {
  if (action.value !== 'extract_characters' && action.value !== 'extract_assets') return false
  const items = props.config.extracted_items
  return Array.isArray(items) && items.length > 0
})
const itemCount = computed(() => {
  const items = props.config.extracted_items
  return Array.isArray(items) ? items.length : 0
})

function onActionChange(next: TextAction) {
  emit('patch', { action: next })
}

function onStyleBlur(event: Event) {
  emit('patch', { style: (event.target as HTMLInputElement).value.trim() })
}

function onEpisodeCountChange(value: number | undefined) {
  emit('patch', { episode_count: value ?? 1 })
}

function onDurationChange(value: number | undefined) {
  emit('patch', { target_duration_sec: value ?? 90 })
}

/** 读取本地 .txt / .md 小说并写入 config.text。 */
async function onImportFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (!/\.(txt|md|markdown)$/i.test(file.name)) {
    ElMessage.warning('仅支持 .txt / .md 文本文件')
    return
  }
  importing.value = true
  try {
    const content = await file.text()
    if (!content.trim()) {
      ElMessage.warning('文件内容为空')
      return
    }
    emit('patch', { text: content, source_filename: file.name })
    ElMessage.success(`已导入「${file.name}」（${content.length} 字）`)
    if (content.length > NOVEL_LENGTH_HINT) {
      ElMessage.info(`内容超过 ${NOVEL_LENGTH_HINT} 字，建议按章节拆分后分多次导入`)
    }
  } catch {
    ElMessage.error('读取文件失败')
  } finally {
    importing.value = false
    input.value = ''
  }
}

function onExpand() {
  emit('expandPrompts', registerAssets.value)
}
</script>

<template>
  <div class="text-props">
    <label class="field">
      <span class="field-label">执行模式</span>
      <el-select
        :model-value="action"
        size="small"
        style="width: 100%"
        @update:model-value="onActionChange"
      >
        <el-option
          v-for="option in TEXT_ACTION_OPTIONS"
          :key="option.value"
          :label="option.label"
          :value="option.value"
        >
          <div class="action-option">
            <span>{{ option.label }}</span>
            <span class="action-hint">{{ option.hint }}</span>
          </div>
        </el-option>
      </el-select>
    </label>

    <!-- 小说导入 -->
    <div v-if="action === 'passthrough' || action === 'novel_to_script'" class="import-row">
      <label class="import-btn">
        <input
          type="file"
          accept=".txt,.md,.markdown,text/plain,text/markdown"
          class="file-input"
          :disabled="importing"
          @change="onImportFile"
        />
        <span>⤓ 导入本地小说 (.txt / .md)</span>
      </label>
    </div>

    <!-- 题材风格 / 时长（小说转剧本） -->
    <template v-if="action === 'novel_to_script'">
      <label class="field">
        <span class="field-label">题材风格</span>
        <el-input
          :model-value="String(config.style ?? '悬疑反转短剧')"
          size="small"
          placeholder="悬疑反转短剧 / 都市甜宠 / 古装权谋"
          @change="onStyleBlur"
        />
      </label>
      <label class="field">
        <span class="field-label">集数</span>
        <el-input-number
          :model-value="Number(config.episode_count ?? 1)"
          :min="1"
          :max="20"
          size="small"
          style="width: 100%"
          @change="onEpisodeCountChange"
        />
      </label>
      <label class="field">
        <span class="field-label">单集目标时长（秒）</span>
        <el-input-number
          :model-value="Number(config.target_duration_sec ?? 90)"
          :min="15"
          :max="600"
          :step="15"
          size="small"
          style="width: 100%"
          @change="onDurationChange"
        />
      </label>
    </template>

    <!-- 字数统计与分章提示 -->
    <p v-if="action === 'passthrough' || action === 'novel_to_script'" class="char-line">
      <span class="char-count" :class="{ 'is-over': overLimit }">{{ charCount }} 字</span>
      <span v-if="overLimit" class="char-hint">
        超过 {{ NOVEL_LENGTH_HINT }} 字，建议按章节拆分
      </span>
    </p>

    <!-- 结构化条目预览 + 一键展开 -->
    <template v-if="action === 'extract_characters' || action === 'extract_assets'">
      <p class="extract-line">
        已提炼 <b>{{ itemCount }}</b> 个条目
        <span v-if="itemCount === 0" class="extract-hint">（先运行该节点生成条目）</span>
      </p>

      <el-checkbox v-model="registerAssets" size="small">
        同时创建资产库草稿
      </el-checkbox>

      <el-button
        size="small"
        type="primary"
        :disabled="!canExpand || running"
        :loading="running"
        style="width: 100%"
        @click="onExpand"
      >
        ⤢ 一键展开生图节点
      </el-button>
    </template>
  </div>
</template>

<style scoped>
.text-props {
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

.action-option {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: space-between;
}

.action-hint {
  font-size: 10px;
  color: var(--sd-text-tertiary);
}

.import-row {
  display: flex;
}

.import-btn {
  display: block;
  flex: 1;
  padding: 5px 0;
  font-size: 11px;
  color: var(--sd-text-secondary);
  text-align: center;
  cursor: pointer;
  background-color: var(--sd-bg-panel-raised);
  border: 1px dashed var(--sd-border-default);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.import-btn:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-primary);
}

.file-input {
  display: none;
}

.char-line {
  display: flex;
  gap: 8px;
  align-items: center;
  margin: 0;
  font-size: 10px;
}

.char-count {
  font-family: var(--sd-font-mono);
  color: var(--sd-text-tertiary);
}

.char-count.is-over {
  color: var(--sd-warning);
}

.char-hint {
  color: var(--sd-warning);
}

.extract-line {
  margin: 0;
  font-size: 11px;
  color: var(--sd-text-secondary);
}

.extract-line b {
  font-family: var(--sd-font-mono);
  color: var(--sd-text-primary);
}

.extract-hint {
  color: var(--sd-text-disabled);
}
</style>
