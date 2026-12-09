<script setup lang="ts">
/**
 * 画布主工作区（M1 占位）。
 *
 * M1 阶段交付深色无限画布外壳：左侧节点工具栏、网格背景、底部缩放控制条、
 * 右侧可折叠抽屉占位。M2 将替换为基于 @vue-flow/core 的真实无限画布引擎。
 */
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { useCanvasStore } from '@/stores/canvas'
import { NODE_TYPE_LABELS, type NodeType } from '@/types/canvas'

const props = defineProps<{ projectId: string }>()

const router = useRouter()
const store = useCanvasStore()

const loadError = ref<string | null>(null)
const drawerOpen = ref(true)
const activeTab = ref<'properties' | 'copilot'>('properties')

const nodePalette: { type: NodeType; icon: string; hint: string }[] = [
  { type: 'text', icon: 'T', hint: 'Prompt / 剧情 / 旁白' },
  { type: 'image', icon: '▣', hint: '角色三视图 / 场景参考' },
  { type: 'video', icon: '▶', hint: '首尾帧 / 图生视频' },
  { type: 'audio', icon: '♪', hint: 'TTS 配音 / BGM' },
  { type: 'script', icon: '☰', hint: '分镜脚本枢纽' },
]

const zoomLabel = computed(() => `${Math.round(store.viewport.zoom * 100)}%`)

function backToHome() {
  void router.push({ name: 'home' })
}

function onPaletteClick(type: NodeType) {
  ElMessage.info(`「${NODE_TYPE_LABELS[type]}节点」将在 M2 无限画布引擎中支持拖拽创建`)
}

function zoomIn() {
  store.setViewport({ ...store.viewport, zoom: Math.min(4, store.viewport.zoom + 0.1) })
}

function zoomOut() {
  store.setViewport({ ...store.viewport, zoom: Math.max(0.1, store.viewport.zoom - 0.1) })
}

function resetZoom() {
  store.setViewport({ x: 0, y: 0, zoom: 1 })
}

async function persistViewport() {
  try {
    await store.persistViewport()
    ElMessage.success('视口已保存')
  } catch {
    // 拦截器已提示
  }
}

onMounted(async () => {
  try {
    await store.loadProject(props.projectId)
  } catch (err) {
    loadError.value = err instanceof Error ? err.message : '加载项目失败'
  }
})
</script>

<template>
  <div class="canvas-view">
    <!-- 顶部栏 -->
    <header class="canvas-topbar">
      <button class="icon-btn" type="button" title="返回项目大厅" @click="backToHome">
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2">
          <path d="M19 12H5M11 18l-6-6 6-6" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>

      <div class="project-title">
        <span class="title-text">{{ store.projectName || '加载中…' }}</span>
        <span class="title-sub sd-mono">{{ store.projectId?.slice(0, 8) }}</span>
      </div>

      <div class="topbar-actions">
        <button class="ghost-btn" type="button" disabled title="M2 支持撤销/重做">撤销</button>
        <button class="ghost-btn" type="button" disabled title="M2 支持撤销/重做">重做</button>
        <span class="divider" />
        <button class="ghost-btn" type="button" @click="persistViewport">保存视口</button>
        <button
          class="ghost-btn"
          type="button"
          :class="{ 'is-active': drawerOpen }"
          @click="drawerOpen = !drawerOpen"
        >
          {{ drawerOpen ? '收起抽屉' : '展开抽屉' }}
        </button>
      </div>
    </header>

    <div class="canvas-body">
      <!-- 左侧节点工具栏 -->
      <aside class="node-palette">
        <button
          v-for="item in nodePalette"
          :key="item.type"
          class="palette-btn"
          :style="{ '--node-color': `var(--sd-node-${item.type})` }"
          type="button"
          :title="`${NODE_TYPE_LABELS[item.type]} — ${item.hint}`"
          @click="onPaletteClick(item.type)"
        >
          <span class="palette-icon">{{ item.icon }}</span>
          <span class="palette-label">{{ NODE_TYPE_LABELS[item.type] }}</span>
        </button>
        <span class="palette-divider" />
        <button class="palette-btn" type="button" title="打组（Ctrl+G，M2 支持）" disabled>
          <span class="palette-icon">⊞</span>
          <span class="palette-label">分组</span>
        </button>
      </aside>

      <!-- 画布区域 -->
      <section class="canvas-stage">
        <div v-if="loadError" class="stage-message">
          <el-empty :description="loadError">
            <el-button @click="backToHome">返回项目大厅</el-button>
          </el-empty>
        </div>

        <template v-else>
          <div class="grid-background" />
          <div class="center-placeholder">
            <div class="placeholder-card">
              <span class="placeholder-badge">M1 · 画布骨架</span>
              <h2 class="placeholder-title">无限画布引擎即将接入</h2>
              <p class="placeholder-desc">
                M2 将在此落地 Vue Flow 专业级无限缩放/平移、五类节点拖拽创建、类型化端口连线、
                小地图与局部重算。当前视口已与后端同步。
              </p>
              <div class="placeholder-hints">
                <span class="hint-chip">双击空白建节点</span>
                <span class="hint-chip">Ctrl+G 打组</span>
                <span class="hint-chip">Ctrl+Z 撤销</span>
              </div>
            </div>
          </div>

          <!-- 底部悬浮控制条 -->
          <div class="floating-bar">
            <div class="zoom-group">
              <button class="zoom-btn" type="button" title="缩小" @click="zoomOut">−</button>
              <span class="zoom-value sd-mono">{{ zoomLabel }}</span>
              <button class="zoom-btn" type="button" title="放大" @click="zoomIn">+</button>
            </div>
            <span class="bar-divider" />
            <button class="zoom-btn wide" type="button" title="重置并适配" @click="resetZoom">
              适配画布
            </button>
            <span class="viewport-readout sd-mono">
              x {{ Math.round(store.viewport.x) }} · y {{ Math.round(store.viewport.y) }}
            </span>
          </div>
        </template>
      </section>

      <!-- 右侧可折叠抽屉 -->
      <Transition name="drawer">
        <aside v-if="drawerOpen" class="drawer">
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
              <p class="drawer-hint">选中画布节点后，在此编辑参数与切换多版 Takes。</p>
              <div class="drawer-placeholder">
                <span class="placeholder-icon">◫</span>
                <p>尚未选中节点</p>
              </div>
            </template>
            <template v-else>
              <p class="drawer-hint">
                AI 导演副驾将支持自然语言直接建节点、连线与批量运行（M4 交付）。
              </p>
              <div class="drawer-placeholder">
                <span class="placeholder-icon">✦</span>
                <p>Copilot 即将上线</p>
              </div>
            </template>
          </div>
        </aside>
      </Transition>
    </div>
  </div>
</template>

<style scoped>
.canvas-view {
  display: flex;
  flex-direction: column;
  height: 100vh;
  overflow: hidden;
  background-color: var(--sd-bg-canvas);
}

/* ---- 顶部栏 ---- */
.canvas-topbar {
  display: flex;
  flex-shrink: 0;
  gap: var(--sd-space-3);
  align-items: center;
  height: var(--sd-topbar-height);
  padding: 0 var(--sd-space-4);
  background-color: var(--sd-bg-panel);
  border-bottom: 1px solid var(--sd-border-subtle);
}

.icon-btn {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.icon-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.project-title {
  display: flex;
  gap: var(--sd-space-2);
  align-items: baseline;
}

.title-text {
  font-size: 14px;
  font-weight: 600;
}

.title-sub {
  padding: 1px 6px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-panel-raised);
  border-radius: var(--sd-radius-sm);
}

.topbar-actions {
  display: flex;
  gap: var(--sd-space-1);
  align-items: center;
  margin-left: auto;
}

.ghost-btn {
  padding: 5px 12px;
  font-size: 12px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.ghost-btn:hover:not(:disabled) {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.ghost-btn:disabled {
  color: var(--sd-text-disabled);
  cursor: not-allowed;
}

.ghost-btn.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: rgba(124, 92, 255, 0.35);
}

.divider,
.bar-divider,
.palette-divider {
  width: 1px;
  height: 16px;
  background-color: var(--sd-border-default);
}

.bar-divider {
  height: 18px;
}

/* ---- 主体 ---- */
.canvas-body {
  display: flex;
  flex: 1;
  min-height: 0;
}

/* ---- 左侧节点工具栏 ---- */
.node-palette {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  gap: var(--sd-space-1);
  align-items: center;
  width: var(--sd-sidebar-width);
  padding: var(--sd-space-3) 0;
  background-color: var(--sd-bg-panel);
  border-right: 1px solid var(--sd-border-subtle);
}

.palette-btn {
  display: flex;
  flex-direction: column;
  gap: 2px;
  align-items: center;
  justify-content: center;
  width: 46px;
  padding: 7px 0;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--sd-radius-md);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.palette-btn:hover:not(:disabled) {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
  border-color: var(--sd-border-default);
}

.palette-btn:disabled {
  color: var(--sd-text-disabled);
  cursor: not-allowed;
}

.palette-icon {
  font-family: var(--sd-font-mono);
  font-size: 15px;
  font-weight: 700;
  color: var(--node-color, var(--sd-text-secondary));
}

.palette-label {
  font-size: 10px;
}

.palette-divider {
  width: 24px;
  margin: var(--sd-space-2) 0;
}

/* ---- 画布区域 ---- */
.canvas-stage {
  position: relative;
  flex: 1;
  min-width: 0;
  overflow: hidden;
  background-color: var(--sd-bg-canvas);
}

.grid-background {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px),
    linear-gradient(rgba(255, 255, 255, 0.06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.06) 1px, transparent 1px);
  background-size:
    20px 20px,
    20px 20px,
    100px 100px,
    100px 100px;
  background-position: center;
}

.center-placeholder {
  position: relative;
  display: grid;
  place-items: center;
  height: 100%;
  padding: var(--sd-space-6);
}

.placeholder-card {
  max-width: 520px;
  padding: var(--sd-space-6);
  text-align: center;
  background-color: rgba(18, 21, 29, 0.86);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-xl);
  box-shadow: var(--sd-shadow-lg);
  backdrop-filter: blur(8px);
}

.placeholder-badge {
  display: inline-block;
  padding: 2px 10px;
  margin-bottom: var(--sd-space-3);
  font-size: 11px;
  color: var(--sd-accent);
  background-color: var(--sd-accent-soft);
  border: 1px solid rgba(61, 219, 217, 0.3);
  border-radius: var(--sd-radius-full);
}

.placeholder-title {
  font-size: 18px;
  font-weight: 600;
}

.placeholder-desc {
  margin-top: var(--sd-space-2);
  font-size: 13px;
  line-height: 1.7;
  color: var(--sd-text-secondary);
}

.placeholder-hints {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-2);
  justify-content: center;
  margin-top: var(--sd-space-4);
}

.hint-chip {
  padding: 3px 10px;
  font-size: 11px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
}

.stage-message {
  display: grid;
  place-items: center;
  height: 100%;
}

/* ---- 底部悬浮控制条 ---- */
.floating-bar {
  position: absolute;
  bottom: var(--sd-space-5);
  left: 50%;
  display: flex;
  gap: var(--sd-space-3);
  align-items: center;
  padding: 6px 12px;
  background-color: rgba(18, 21, 29, 0.94);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-full);
  box-shadow: var(--sd-shadow-md);
  transform: translateX(-50%);
  backdrop-filter: blur(10px);
}

.zoom-group {
  display: flex;
  gap: 2px;
  align-items: center;
}

.zoom-btn {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  font-size: 13px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: none;
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.zoom-btn:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.zoom-btn.wide {
  width: auto;
  padding: 0 8px;
  font-size: 11px;
}

.zoom-value {
  min-width: 42px;
  font-size: 11px;
  color: var(--sd-text-primary);
  text-align: center;
}

.viewport-readout {
  font-size: 10px;
  color: var(--sd-text-disabled);
}

/* ---- 右侧抽屉 ---- */
.drawer {
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
  width: var(--sd-drawer-width);
  background-color: var(--sd-bg-panel);
  border-left: 1px solid var(--sd-border-subtle);
}

.drawer-tabs {
  display: flex;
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

.drawer-hint {
  font-size: 12px;
  line-height: 1.6;
  color: var(--sd-text-tertiary);
}

.drawer-placeholder {
  display: flex;
  flex-direction: column;
  gap: var(--sd-space-2);
  align-items: center;
  padding: var(--sd-space-8) 0;
  font-size: 12px;
  color: var(--sd-text-disabled);
}

.placeholder-icon {
  font-size: 22px;
  color: var(--sd-border-strong);
}

/* ---- 抽屉过渡 ---- */
.drawer-enter-active,
.drawer-leave-active {
  transition: all var(--sd-duration-base) var(--sd-ease);
}

.drawer-enter-from,
.drawer-leave-to {
  opacity: 0;
  transform: translateX(16px);
}
</style>
