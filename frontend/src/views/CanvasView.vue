<script setup lang="ts">
/**
 * 画布主工作区。
 *
 * 本视图只负责「页面骨架与组件编排」：
 * - CanvasTopBar：返回 / 撤销重做 / 抽屉开关
 * - NodePalette：左侧节点工具栏
 * - InfiniteCanvas：Vue Flow 无限画布引擎
 * - PropertyDrawer：右侧属性 / Takes / AI 导演抽屉
 *
 * 全部画布状态与后端同步都在 stores/canvas.ts，交互细节见各子组件。
 */
import { ElMessage } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import CanvasTopBar from '@/components/canvas/CanvasTopBar.vue'
import InfiniteCanvas from '@/components/canvas/InfiniteCanvas.vue'
import NodePalette from '@/components/canvas/NodePalette.vue'
import PropertyDrawer from '@/components/canvas/PropertyDrawer.vue'
import { useCanvasStore } from '@/stores/canvas'
import type { NodeType } from '@/types/canvas'

const props = defineProps<{ projectId: string }>()

const router = useRouter()
const store = useCanvasStore()

const drawerOpen = ref(true)
const loadError = ref<string | null>(null)
const canvasRef = ref<InstanceType<typeof InfiniteCanvas> | null>(null)

const hasSelection = computed(() => store.selectedNodeIds.length > 0)

function backToHome() {
  void router.push({ name: 'home' })
}

function toggleDrawer() {
  drawerOpen.value = !drawerOpen.value
}

function onPaletteAdd(type: NodeType) {
  canvasRef.value?.addNodeAtCenter(type)
}

async function onPaletteGroup() {
  if (store.selectedNodeIds.length === 0) {
    ElMessage.info('请先在画布上选中要打组的节点（Shift 多选或框选）')
    return
  }
  const group = await store.groupNodes(store.selectedNodeIds)
  if (group) ElMessage.success('已打组')
}

onMounted(async () => {
  try {
    await store.loadCanvas(props.projectId)
  } catch (err) {
    loadError.value = err instanceof Error ? err.message : '加载画布失败'
  }
})
</script>

<template>
  <div class="canvas-view">
    <CanvasTopBar
      :drawer-open="drawerOpen"
      @back="backToHome"
      @toggle-drawer="toggleDrawer"
      @undo="store.undo()"
      @redo="store.redo()"
    />

    <div class="canvas-body">
      <NodePalette @add="onPaletteAdd" @group="onPaletteGroup" />

      <section class="canvas-stage">
        <div v-if="loadError" class="stage-message">
          <el-empty :description="loadError">
            <el-button @click="backToHome">返回项目大厅</el-button>
          </el-empty>
        </div>

        <div v-else-if="store.loading" class="stage-message">
          <el-skeleton animated style="width: 100%; height: 100%">
            <template #template>
              <el-skeleton-item variant="rect" style="width: 100%; height: 100%" />
            </template>
          </el-skeleton>
        </div>

        <InfiniteCanvas v-else ref="canvasRef" />

        <!-- 空画布引导 -->
        <div v-if="!loadError && !store.loading && store.nodes.length === 0" class="empty-overlay">
          <div class="empty-card">
            <h2 class="empty-title">开始构建你的短剧工作流</h2>
            <p class="empty-desc">
              在空白处双击或右键添加节点，从左到右拖拽连线成为 DAG 工作流。
            </p>
            <div class="empty-chips">
              <span class="chip">双击空白建节点</span>
              <span class="chip">Ctrl+G 打组</span>
              <span class="chip">Ctrl+Z 撤销</span>
              <span class="chip">Delete 删除</span>
            </div>
          </div>
        </div>
      </section>

      <Transition name="drawer">
        <aside v-if="drawerOpen" class="drawer-shell">
          <PropertyDrawer />
        </aside>
      </Transition>
    </div>

    <!-- 底部状态提示 -->
    <div v-if="hasSelection" class="selection-hint">
      已选中 {{ store.selectedNodeIds.length }} 个节点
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

.canvas-body {
  display: flex;
  flex: 1;
  min-height: 0;
}

.canvas-stage {
  position: relative;
  flex: 1;
  min-width: 0;
  overflow: hidden;
}

.stage-message {
  display: grid;
  place-items: center;
  height: 100%;
  padding: var(--sd-space-6);
}

.empty-overlay {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  pointer-events: none;
}

.empty-card {
  max-width: 480px;
  padding: var(--sd-space-6);
  text-align: center;
  background-color: rgba(18, 21, 29, 0.82);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-xl);
  box-shadow: var(--sd-shadow-lg);
  backdrop-filter: blur(6px);
}

.empty-title {
  font-size: 17px;
  font-weight: 600;
}

.empty-desc {
  margin-top: var(--sd-space-2);
  font-size: 12px;
  line-height: 1.7;
  color: var(--sd-text-secondary);
}

.empty-chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-2);
  justify-content: center;
  margin-top: var(--sd-space-4);
}

.chip {
  padding: 3px 10px;
  font-size: 11px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
}

.drawer-shell {
  flex-shrink: 0;
  width: var(--sd-drawer-width);
  border-left: 1px solid var(--sd-border-subtle);
}

.selection-hint {
  position: absolute;
  bottom: var(--sd-space-5);
  left: calc(var(--sd-sidebar-width) + var(--sd-space-5));
  padding: 4px 10px;
  font-size: 11px;
  color: var(--sd-text-secondary);
  background-color: rgba(18, 21, 29, 0.9);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-full);
  pointer-events: none;
}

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
