<script setup lang="ts">
/**
 * AI 导演对话面板：输入自然语言 → 后端规划并执行 → 画布实时刷新。
 */
import { ElMessage } from 'element-plus'
import { nextTick, reactive, ref } from 'vue'

import copilotApi from '@/api/copilot'
import { useCanvasStore } from '@/stores/canvas'
import type { CopilotMessage } from '@/types/copilot'

const store = useCanvasStore()

const instruction = ref('')
const sending = ref(false)
const dryRun = ref(false)
const messages = reactive<CopilotMessage[]>([])
const listRef = ref<HTMLDivElement | null>(null)

const examples = [
  '帮我做一个 4 镜头的悬疑反转短剧开场',
  '做一个 2 镜头的甜宠短剧，带配音',
  '先建角色参考图，再连分镜和视频',
]

function nowId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

function nowLabel(): string {
  return new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

async function scrollToBottom() {
  await nextTick()
  const el = listRef.value
  if (el) el.scrollTop = el.scrollHeight
}

function useExample(text: string) {
  instruction.value = text
}

async function send() {
  const text = instruction.value.trim()
  if (!text || sending.value) return
  if (!store.projectId) {
    ElMessage.warning('请先打开一个画布项目')
    return
  }

  messages.push({ id: nowId(), role: 'user', content: text, createdAt: nowLabel() })
  instruction.value = ''
  sending.value = true
  await scrollToBottom()

  try {
    const result = await copilotApi.chat(store.projectId, {
      instruction: text,
      dry_run: dryRun.value,
    })

    if (result.dry_run) {
      const planText =
        result.plan?.summary ||
        (result.plan?.skills || []).map((s) => `· ${s.skill}`).join('\n') ||
        '（无计划）'
      messages.push({
        id: nowId(),
        role: 'assistant',
        content: `【预览】${planText}`,
        createdAt: nowLabel(),
      })
    } else {
      await store.refreshCanvas()
      const created = result.created_node_ids.length
      const errorCount = result.errors.length
      const lines = [
        result.summary || '已执行画布计划',
        `画布现有 ${result.node_count} 节点 / ${result.edge_count} 连线`,
        created > 0 ? `本次新增 ${created} 个节点` : '',
        errorCount > 0 ? `有 ${errorCount} 项被跳过（类型或环校验不通过）` : '',
      ].filter(Boolean)

      messages.push({
        id: nowId(),
        role: 'assistant',
        content: lines.join('\n'),
        createdAt: nowLabel(),
        stats: {
          nodeCount: result.node_count,
          edgeCount: result.edge_count,
          created,
          errorCount,
        },
      })
      if (errorCount === 0) {
        ElMessage.success(`已生成 ${created} 个节点`)
      }
    }
  } catch {
    messages.push({
      id: nowId(),
      role: 'assistant',
      content: '规划失败，请检查后端服务或模型配置。',
      createdAt: nowLabel(),
    })
  } finally {
    sending.value = false
    await scrollToBottom()
  }
}

function clearHistory() {
  messages.splice(0, messages.length)
}
</script>

<template>
  <div class="copilot-panel">
    <header class="copilot-head">
      <span class="head-title">✦ AI 导演</span>
      <button
        v-if="messages.length > 0"
        class="clear-btn"
        type="button"
        title="清空对话"
        @click="clearHistory"
      >
        清空
      </button>
    </header>

    <div ref="listRef" class="message-list">
      <div v-if="messages.length === 0" class="empty-state">
        <p class="empty-title">用一句话生成整条工作流</p>
        <p class="empty-desc">
          AI 导演会直接在画布上创建合法 DAG 节点并连好线，随后可逐节点运行出片。
        </p>
        <div class="examples">
          <button
            v-for="item in examples"
            :key="item"
            class="example-chip"
            type="button"
            @click="useExample(item)"
          >
            {{ item }}
          </button>
        </div>
      </div>

      <div
        v-for="message in messages"
        :key="message.id"
        class="message"
        :class="message.role === 'user' ? 'is-user' : 'is-assistant'"
      >
        <p class="message-text">{{ message.content }}</p>
        <p class="message-meta">
          <span>{{ message.role === 'user' ? '你' : 'AI 导演' }}</span>
          <span>{{ message.createdAt }}</span>
        </p>
      </div>
    </div>

    <footer class="composer">
      <el-input
        v-model="instruction"
        type="textarea"
        :rows="2"
        resize="none"
        placeholder="描述你想做的视频，例如：帮我做一个 4 镜头的悬疑反转短剧开场"
        :disabled="sending"
        @keydown.enter.exact.prevent="send"
      />
      <div class="composer-row">
        <el-switch v-model="dryRun" size="small" active-text="仅预览计划" />
        <el-button type="primary" size="small" :loading="sending" @click="send">
          {{ sending ? '规划中…' : '发送指令' }}
        </el-button>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.copilot-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.copilot-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: var(--sd-space-2);
  border-bottom: 1px solid var(--sd-border-subtle);
}

.head-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--sd-text-secondary);
}

.clear-btn {
  padding: 2px 8px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
}

.clear-btn:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-border-default);
}

.message-list {
  flex: 1;
  min-height: 0;
  padding: var(--sd-space-3) 0;
  overflow-y: auto;
}

.empty-state {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: var(--sd-space-3) 0;
}

.empty-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--sd-text-primary);
}

.empty-desc {
  font-size: 11px;
  line-height: 1.6;
  color: var(--sd-text-tertiary);
}

.examples {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: var(--sd-space-2);
}

.example-chip {
  padding: 6px 9px;
  font-size: 11px;
  color: var(--sd-text-secondary);
  text-align: left;
  cursor: pointer;
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.example-chip:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-primary-border);
}

.message {
  padding: 8px 10px;
  margin-bottom: 8px;
  border-radius: var(--sd-radius-sm);
}

.message.is-user {
  background-color: var(--sd-primary-soft);
  border: 1px solid var(--sd-primary-border-soft);
}

.message.is-assistant {
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-subtle);
}

.message-text {
  font-size: 11px;
  line-height: 1.65;
  color: var(--sd-text-secondary);
  white-space: pre-wrap;
}

.message-meta {
  display: flex;
  gap: 8px;
  justify-content: space-between;
  margin-top: 4px;
  font-size: 9px;
  color: var(--sd-text-disabled);
}

.composer {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: var(--sd-space-3);
  border-top: 1px solid var(--sd-border-subtle);
}

.composer-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
</style>
