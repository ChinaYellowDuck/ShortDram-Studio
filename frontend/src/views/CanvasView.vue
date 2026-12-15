<script setup lang="ts">
/**
 * 画布主工作区。
 *
 * 本视图只负责「页面骨架与组件编排」：
 * - CanvasTopBar：返回 / 撤销重做 / 模板库 / 导出 / 抽屉开关
 * - NodePalette：左侧节点工具栏（含资产库开关）
 * - AssetLibraryPanel：左侧可折叠资产抽屉（v1.1）
 * - InfiniteCanvas：Vue Flow 无限画布引擎
 * - PropertyDrawer：右侧属性 / Takes / AI 导演抽屉
 * - TemplateLibraryDialog：模板库
 *
 * 全部画布状态与后端同步都在 stores/canvas.ts，交互细节见各子组件。
 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import templatesApi from '@/api/templates'
import AssetLibraryPanel from '@/components/canvas/AssetLibraryPanel.vue'
import CanvasTopBar from '@/components/canvas/CanvasTopBar.vue'
import ExportDrawer from '@/components/canvas/ExportDrawer.vue'
import InfiniteCanvas from '@/components/canvas/InfiniteCanvas.vue'
import NodePalette from '@/components/canvas/NodePalette.vue'
import PropertyDrawer from '@/components/canvas/PropertyDrawer.vue'
import TemplateLibraryDialog from '@/components/canvas/TemplateLibraryDialog.vue'
import { useCanvasStore } from '@/stores/canvas'
import type { Asset } from '@/types/asset'
import type { NodeType } from '@/types/canvas'

const props = defineProps<{ projectId: string }>()

const router = useRouter()
const store = useCanvasStore()

const drawerOpen = ref(true)
const assetsOpen = ref(false)
const loadError = ref<string | null>(null)
const canvasRef = ref<InstanceType<typeof InfiniteCanvas> | null>(null)
const assetPanelRef = ref<InstanceType<typeof AssetLibraryPanel> | null>(null)
const templateDialogOpen = ref(false)
const exportDrawerOpen = ref(false)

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

/** v1.1：把资产库条目放入画布（视口中心）。 */
function onPlaceAsset(asset: Asset) {
  void canvasRef.value?.placeAssetAtCenter(asset.id, asset.name)
}

/** 资产面板刷新（放置成功后同步刷新，保证两侧一致）。 */
function refreshAssetPanel() {
  void assetPanelRef.value?.refresh()
}

defineExpose({ refreshAssetPanel })

/** 把当前分组（优先）或整张画布保存为模板。 */
async function saveAsTemplate() {
  if (!store.projectId) return

  const selectedGroup = store.selectedNodeIds
    .map((id) => store.nodeMap.get(id))
    .find((node) => node?.node_type === 'group')

  let source: 'group' | 'canvas' = 'canvas'
  let groupId: string | null = null

  if (selectedGroup) {
    source = 'group'
    groupId = selectedGroup.id
  } else if (store.nodes.length === 0) {
    ElMessage.warning('画布为空，无法保存为模板')
    return
  }

  let name = ''
  try {
    const result = await ElMessageBox.prompt(
      source === 'group'
        ? `将分组「${selectedGroup?.title}」内的节点保存为模板`
        : '将整张画布保存为模板',
      '保存为模板',
      {
        confirmButtonText: '保存',
        cancelButtonText: '取消',
        inputValue: source === 'group' ? `${selectedGroup?.title ?? '分组'}模板` : '我的工作流',
        inputPlaceholder: '模板名称',
      },
    )
    name = (result.value || '').trim()
  } catch {
    return
  }
  if (!name) {
    ElMessage.warning('模板名称不能为空')
    return
  }

  try {
    const template = await templatesApi.saveFromProject(store.projectId, {
      name,
      source,
      group_id: groupId,
      category: 'custom',
    })
    const nodes = template.graph_snapshot.nodes?.length ?? 0
    ElMessage.success(`已保存模板「${template.name}」（${nodes} 个节点）`)
  } catch {
    // 拦截器已提示
  }
}

function onTemplateApplied() {
  void store.refreshCanvas()
}

function onProjectCreated(projectId: string) {
  void router.push({ name: 'canvas', params: { projectId } })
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
      @open-templates="templateDialogOpen = true"
      @save-as-template="saveAsTemplate"
      @open-export="exportDrawerOpen = true"
    />

    <div class="canvas-body">
      <NodePalette
        :assets-open="assetsOpen"
        @add="onPaletteAdd"
        @group="onPaletteGroup"
        @toggle-assets="assetsOpen = !assetsOpen"
      />

      <Transition name="asset-panel">
        <AssetLibraryPanel
          v-if="assetsOpen"
          ref="assetPanelRef"
          :project-id="store.projectId ?? props.projectId"
          @place="onPlaceAsset"
          @close="assetsOpen = false"
        />
      </Transition>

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

    <TemplateLibraryDialog
      v-model="templateDialogOpen"
      :project-id="store.projectId"
      @applied="onTemplateApplied"
      @created="onProjectCreated"
    />

    <ExportDrawer v-model="exportDrawerOpen" />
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
  background-color: var(--sd-surface-overlay);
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
  background-color: var(--sd-surface-bar);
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

/* v1.1：资产抽屉从左侧滑入 */
.asset-panel-enter-active,
.asset-panel-leave-active {
  transition: all var(--sd-duration-base) var(--sd-ease);
}

.asset-panel-enter-from,
.asset-panel-leave-to {
  opacity: 0;
  transform: translateX(-16px);
}
</style>
