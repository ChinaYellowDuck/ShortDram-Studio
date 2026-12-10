<script setup lang="ts">
/** 右侧属性抽屉：编辑选中节点参数、切换多版 Takes、AI 导演占位、节点执行。 */
import { ElMessage } from 'element-plus'
import { computed, ref, watch } from 'vue'

import { useJobPolling } from '@/composables/useJobPolling'
import { useCanvasStore } from '@/stores/canvas'
import type { CanvasNode } from '@/types/canvas'
import { NODE_TYPE_LABELS, NODE_TYPE_COLORS } from '@/types/canvas'
import TakesPanel from './TakesPanel.vue'

const store = useCanvasStore()
const activeTab = ref<'properties' | 'copilot'>('properties')
const polling = useJobPolling()

const node = computed<CanvasNode | null>(() => store.currentNode)

/** 当前节点的运行进度状态。 */
const runState = computed(() =>
  node.value ? polling.stateOf(`node:${node.value.id}`) : { running: false, progress: 0 },
)

async function runSelectedNode() {
  const current = node.value
  if (!current) return
  const job = await store.runNode(current.id)
  if (!job) return

  polling.start(`node:${current.id}`, job, {
    onFinish: async (latest) => {
      await store.refreshCanvas()
      if (latest.status === 'success') {
        ElMessage.success('执行完成，已生成新版本')
      } else if (latest.status === 'failed') {
        ElMessage.error(`执行失败：${latest.error_message ?? '未知错误'}`)
      }
    },
  })
}

async function runSelectedDownstream() {
  const current = node.value
  if (!current) return
  const job = await store.runDownstream(current.id, true)
  if (!job) return
  ElMessage.info('已提交局部重算')
  polling.start(`node:${current.id}:downstream`, job, {
    onFinish: async (latest) => {
      await store.refreshCanvas()
      if (latest.status === 'success') {
        const total = (latest.result?.total as number | undefined) ?? 0
        ElMessage.success(`局部重算完成，共 ${total} 个节点`)
      } else if (latest.status === 'failed') {
        ElMessage.error(`局部重算失败：${latest.error_message ?? '未知错误'}`)
      }
    },
  })
}

async function expandSelectedScript() {
  const current = node.value
  if (!current) return
  const job = await store.expandScript(current.id, { create_video: true, create_audio: true })
  if (!job) return
  if (job.status === 'failed') {
    ElMessage.error(`一键展开失败：${job.error_message ?? '未知错误'}`)
    return
  }
  await store.refreshCanvas()
  const shots = (job.result?.shot_count as number | undefined) ?? 0
  ElMessage.success(`已展开 ${shots} 个镜头`)
}

async function cancelSelectedRun() {
  const current = node.value
  if (!current) return
  await polling.cancel(`node:${current.id}`)
  ElMessage.info('已请求取消')
}

// ---- 参数表单（本地编辑，防抖落库） ----
const title = ref('')
const textValue = ref('')
const promptValue = ref('')
const aspectRatio = ref('9:16')
const duration = ref(5)
const voice = ref('default')
const emotion = ref('平静')
const model = ref('mock')

watch(
  node,
  (current) => {
    if (!current) return
    title.value = current.title
    const config = current.config ?? {}
    textValue.value = String(config.text ?? config.story ?? '')
    promptValue.value = String(config.prompt ?? '')
    aspectRatio.value = String(config.aspect_ratio ?? '9:16')
    duration.value = Number(config.duration ?? 5)
    voice.value = String(config.voice ?? 'default')
    emotion.value = String(config.emotion ?? '平静')
    model.value = String(config.model ?? 'mock')
  },
  { immediate: true },
)

async function commit(patch: Record<string, unknown>, record = true) {
  if (!node.value) return
  await store.updateNode(node.value.id, patch as Partial<CanvasNode>, { record })
}

async function saveTitle() {
  if (!node.value || title.value === node.value.title) return
  await commit({ title: title.value })
}

async function saveConfig() {
  if (!node.value) return
  const current = { ...(node.value.config ?? {}) }
  const next: Record<string, unknown> = { ...current }
  const type = node.value.node_type

  if (type === 'text' || type === 'script') next.text = textValue.value
  if (type === 'image' || type === 'video') next.prompt = promptValue.value
  if (type === 'video') {
    next.aspect_ratio = aspectRatio.value
    next.duration = duration.value
    next.model = model.value
  }
  if (type === 'audio') {
    next.voice = voice.value
    next.emotion = emotion.value
  }
  await commit({ config: next })
}

const accent = computed(() =>
  node.value ? NODE_TYPE_COLORS[node.value.node_type] : 'var(--sd-primary)',
)
const typeLabel = computed(() =>
  node.value ? NODE_TYPE_LABELS[node.value.node_type] : '',
)

const statusLabels: Record<string, string> = {
  idle: '待运行',
  running: '运行中',
  success: '已完成',
  error: '失败',
  stale: '待重算',
}
</script>

<template>
  <div class="property-drawer">
    <div class="drawer-tabs">
      <button
        class="drawer-tab"
        :class="{ 'is-active': activeTab === 'properties' }"
        type="button"
        @click="activeTab = 'properties'"
      >
        节点属性
      </button>
      <button
        class="drawer-tab"
        :class="{ 'is-active': activeTab === 'copilot' }"
        type="button"
        @click="activeTab = 'copilot'"
      >
        AI 导演
      </button>
    </div>

    <div class="drawer-content">
      <template v-if="activeTab === 'properties'">
        <template v-if="node">
          <!-- 节点标识 -->
          <header class="node-identity" :style="{ borderColor: accent }">
            <span class="type-tag" :style="{ color: accent, background: `${accent}1f` }">
              {{ typeLabel }}
            </span>
            <span class="status-tag">{{ statusLabels[node.status] ?? node.status }}</span>
          </header>

          <!-- 标题 -->
          <label class="field">
            <span class="field-label">节点标题</span>
            <el-input v-model="title" size="small" @blur="saveTitle" @keyup.enter="saveTitle" />
          </label>

          <!-- 文本 / 脚本 -->
          <label v-if="node.node_type === 'text' || node.node_type === 'script'" class="field">
            <span class="field-label">{{ node.node_type === 'script' ? '故事梗概' : '文本内容' }}</span>
            <el-input
              v-model="textValue"
              type="textarea"
              :rows="6"
              placeholder="输入 Prompt、剧情或故事梗概…"
              @blur="saveConfig"
            />
          </label>

          <!-- 图片 / 视频 Prompt -->
          <label v-if="node.node_type === 'image' || node.node_type === 'video'" class="field">
            <span class="field-label">画面提示词</span>
            <el-input
              v-model="promptValue"
              type="textarea"
              :rows="4"
              placeholder="描述画面内容、风格、光线…"
              @blur="saveConfig"
            />
          </label>

          <!-- 视频参数 -->
          <template v-if="node.node_type === 'video'">
            <label class="field">
              <span class="field-label">画幅</span>
              <el-select v-model="aspectRatio" size="small" @change="saveConfig">
                <el-option label="9:16 竖屏" value="9:16" />
                <el-option label="16:9 横屏" value="16:9" />
                <el-option label="1:1 方形" value="1:1" />
              </el-select>
            </label>
            <label class="field">
              <span class="field-label">时长（秒）</span>
              <el-input-number
                v-model="duration"
                :min="1"
                :max="30"
                size="small"
                style="width: 100%"
                @change="saveConfig"
              />
            </label>
            <label class="field">
              <span class="field-label">视频模型</span>
              <el-input v-model="model" size="small" @blur="saveConfig" />
            </label>
          </template>

          <!-- 音频参数 -->
          <template v-if="node.node_type === 'audio'">
            <label class="field">
              <span class="field-label">音色</span>
              <el-input v-model="voice" size="small" @blur="saveConfig" />
            </label>
            <label class="field">
              <span class="field-label">情绪</span>
              <el-input v-model="emotion" size="small" @blur="saveConfig" />
            </label>
          </template>

          <!-- 多版 Takes -->
          <TakesPanel :node="node" />

          <!-- 执行操作 -->
          <div v-if="node.node_type !== 'group'" class="run-section">
            <el-button
              type="primary"
              size="small"
              :loading="runState.running"
              style="width: 100%"
              @click="runSelectedNode"
            >
              {{ runState.running ? `运行中 ${Math.round(runState.progress)}%` : '▶ 运行此节点' }}
            </el-button>

            <div class="run-sub-actions">
              <el-button size="small" @click="runSelectedDownstream">局部重算下游</el-button>
              <el-button
                v-if="node.node_type === 'script'"
                size="small"
                @click="expandSelectedScript"
              >
                ⤢ 一键展开分镜
              </el-button>
              <el-button
                v-if="runState.running"
                size="small"
                type="danger"
                plain
                @click="cancelSelectedRun"
              >
                取消
              </el-button>
            </div>
          </div>

          <!-- 操作区 -->
          <div class="node-actions">
            <el-button size="small" @click="store.duplicateNode(node.id)">复制分支</el-button>
            <el-button v-if="node.node_type === 'group'" size="small" @click="store.ungroup(node.id)">
              解组
            </el-button>
            <el-button size="small" type="danger" plain @click="store.deleteNodes([node.id])">
              删除节点
            </el-button>
          </div>
        </template>

        <div v-else class="empty-state">
          <span class="empty-icon">◫</span>
          <p>未选中节点</p>
          <p class="empty-hint">在画布上点击任意节点以编辑参数</p>
        </div>
      </template>

      <template v-else>
        <div class="copilot-panel">
          <p class="copilot-desc">
            用自然语言让 AI 导演直接在画布上建节点、连线并运行。
          </p>
          <el-input
            type="textarea"
            :rows="3"
            placeholder="例如：帮我做一个 4 镜头的悬疑反转短剧开场…"
            disabled
          />
          <el-button type="primary" disabled style="margin-top: 10px; width: 100%">
            发送指令（M4 交付）
          </el-button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.property-drawer {
  display: flex;
  flex-direction: column;
  height: 100%;
  background-color: var(--sd-bg-panel);
}

.drawer-tabs {
  display: flex;
  flex-shrink: 0;
  border-bottom: 1px solid var(--sd-border-subtle);
}

.drawer-tab {
  flex: 1;
  padding: 10px 0;
  font-size: 12px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: none;
  border-bottom: 2px solid transparent;
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.drawer-tab:hover {
  color: var(--sd-text-secondary);
}

.drawer-tab.is-active {
  color: var(--sd-text-primary);
  border-bottom-color: var(--sd-primary);
}

.drawer-content {
  flex: 1;
  padding: var(--sd-space-4);
  overflow-y: auto;
}

.node-identity {
  display: flex;
  gap: 8px;
  align-items: center;
  padding-bottom: var(--sd-space-3);
  margin-bottom: var(--sd-space-3);
  border-bottom: 1px solid var(--sd-border-subtle);
}

.type-tag,
.status-tag {
  padding: 2px 8px;
  font-size: 11px;
  border-radius: var(--sd-radius-full);
}

.status-tag {
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
}

.field {
  display: block;
  margin-bottom: var(--sd-space-3);
}

.field-label {
  display: block;
  margin-bottom: 4px;
  font-size: 11px;
  color: var(--sd-text-tertiary);
}

.node-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding-top: var(--sd-space-3);
  margin-top: var(--sd-space-3);
  border-top: 1px solid var(--sd-border-subtle);
}

.run-section {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: var(--sd-space-3);
  margin-top: var(--sd-space-3);
  border-top: 1px solid var(--sd-border-subtle);
}

.run-sub-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.empty-state {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: center;
  padding: var(--sd-space-8) 0;
  font-size: 12px;
  color: var(--sd-text-disabled);
}

.empty-icon {
  font-size: 26px;
  color: var(--sd-border-strong);
}

.empty-hint {
  font-size: 11px;
}

.copilot-panel {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.copilot-desc {
  font-size: 12px;
  line-height: 1.6;
  color: var(--sd-text-secondary);
}
</style>
