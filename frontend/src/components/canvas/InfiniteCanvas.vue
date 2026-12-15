<script setup lang="ts">
/**
 * 无限画布引擎视图（@vue-flow/core）。
 *
 * 交互逻辑全部在 `composables/useInfiniteCanvas.ts`，
 * 本组件只做模板绑定与组件注册，保持精简。
 */
import { Background } from '@vue-flow/background'
import { MiniMap } from '@vue-flow/minimap'
import { VueFlow } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/minimap/dist/style.css'
import { nextTick, onMounted, ref } from 'vue'

import { PALETTE_ITEMS, useInfiniteCanvas } from '@/composables/useInfiniteCanvas'
import { useAssetDrop } from '@/composables/useAssetDrop'
import { useThemeColor } from '@/composables/useThemeColors'
import type { CanvasNode } from '@/types/canvas'

import './infinite-canvas.css'

const wrapper = ref<HTMLDivElement | null>(null)

const {
  store,
  flow,
  menuVisible,
  menuPosition,
  zoomLabel,
  flowNodes,
  flowEdges,
  groupChildCounts,
  nodeTypes,
  openNodeMenu,
  closeMenu,
  addNode,
  addNodeAtCenter,
  onNodeDrag,
  onNodeDragStop,
  onConnect,
  onSelectionChange,
  handleDuplicate,
  handleRemoveNode,
  handleRunNode,
  handleUngroup,
  handleCollapse,
  handleExpandScript,
  handleExpandPrompts,
  progressFor,
  cancelRun,
  handleSelectTake,
  zoomIn,
  zoomOut,
  fitView,
  resetViewport,
  onViewportChange,
} = useInfiniteCanvas(wrapper)

/** v1.1：资产拖入画布的落位处理 */
const { onDragOver, onDrop, placeAssetAtCenter } = useAssetDrop(wrapper, (pos) =>
  flow.project(pos),
)

/** 小地图节点配色（跟随主题） */
const {
  gridPattern,
  minimapBg,
  minimapMask,
  minimapNode,
} = useThemeColor()

function minimapNodeColor(): string {
  return minimapNode.value
}

/** 文本节点「一键展开生图节点」事件（v1.1-2）。 */
function onExpandPrompts(node: CanvasNode, registerAssets?: boolean) {
  void handleExpandPrompts(node, registerAssets ?? false)
}

onMounted(async () => {
  await nextTick()
  const v = store.viewport
  flow.setViewport({ x: v.x, y: v.y, zoom: v.zoom })
})

defineExpose({ fitView, zoomIn, zoomOut, resetViewport, addNodeAtCenter, placeAssetAtCenter })
</script>

<template>
  <div
    ref="wrapper"
    class="infinite-canvas"
    @contextmenu="openNodeMenu"
    @dragover="onDragOver"
    @drop="onDrop"
  >
    <VueFlow
      :nodes="flowNodes"
      :edges="flowEdges"
      :node-types="nodeTypes"
      :default-viewport="store.viewport"
      :min-zoom="0.1"
      :max-zoom="4"
      :snap-to-grid="false"
      :connection-radius="26"
      :delete-key-code="null"
      class="flow"
      @connect="onConnect"
      @node-drag="onNodeDrag"
      @node-drag-stop="onNodeDragStop"
      @selection-change="onSelectionChange"
      @viewport-change-end="onViewportChange"
    >
      <Background :gap="20" :size="1" :pattern-color="gridPattern" />
      <MiniMap
        :node-color="minimapNodeColor"
        :mask-color="minimapMask"
        :style="{ backgroundColor: minimapBg }"
        pannable
        zoomable
        class="minimap"
      />

      <template #node-text="{ data }">
        <component
          :is="nodeTypes.text"
          :node="data.node"
          :selected="data.selected"
          :progress="progressFor(data.node.id)"
          @cancel-run="cancelRun(data.node.id)"
          @duplicate="handleDuplicate"
          @expand-prompts="onExpandPrompts"
          @remove="handleRemoveNode"
          @run="handleRunNode"
        />
      </template>
      <template #node-image="{ data }">
        <component
          :is="nodeTypes.image"
          :node="data.node"
          :selected="data.selected"
          :progress="progressFor(data.node.id)"
          @cancel-run="cancelRun(data.node.id)"
          @duplicate="handleDuplicate"
          @remove="handleRemoveNode"
          @run="handleRunNode"
        />
      </template>
      <template #node-video="{ data }">
        <component
          :is="nodeTypes.video"
          :node="data.node"
          :selected="data.selected"
          :progress="progressFor(data.node.id)"
          @cancel-run="cancelRun(data.node.id)"
          @duplicate="handleDuplicate"
          @remove="handleRemoveNode"
          @run="handleRunNode"
          @select-take="handleSelectTake"
        />
      </template>
      <template #node-audio="{ data }">
        <component
          :is="nodeTypes.audio"
          :node="data.node"
          :selected="data.selected"
          :progress="progressFor(data.node.id)"
          @cancel-run="cancelRun(data.node.id)"
          @duplicate="handleDuplicate"
          @remove="handleRemoveNode"
          @run="handleRunNode"
        />
      </template>
      <template #node-script="{ data }">
        <component
          :is="nodeTypes.script"
          :node="data.node"
          :selected="data.selected"
          :progress="progressFor(data.node.id)"
          @cancel-run="cancelRun(data.node.id)"
          @duplicate="handleDuplicate"
          @expand="handleExpandScript"
          @remove="handleRemoveNode"
          @run="handleRunNode"
        />
      </template>
      <template #node-group="{ data }">
        <component
          :is="nodeTypes.group"
          :node="data.node"
          :selected="data.selected"
          :child-count="groupChildCounts[data.node.id] ?? 0"
          @collapse="handleCollapse"
          @duplicate="handleDuplicate"
          @remove="handleRemoveNode"
          @run="handleRunNode"
          @ungroup="handleUngroup"
        />
      </template>
    </VueFlow>

    <!-- 快捷建节点菜单 -->
    <Transition name="menu">
      <div
        v-if="menuVisible"
        class="node-menu"
        :style="{ left: `${menuPosition.x}px`, top: `${menuPosition.y}px` }"
        @click.stop
      >
        <p class="menu-title">添加节点</p>
        <button
          v-for="item in PALETTE_ITEMS"
          :key="item.type"
          class="menu-item"
          type="button"
          @click="addNode(item.type)"
        >
          <span class="menu-dot" :style="{ background: `var(--sd-node-${item.type})` }" />
          <span class="menu-label">{{ item.label }}</span>
          <span class="menu-hint">{{ item.hint }}</span>
        </button>
      </div>
    </Transition>

    <div v-if="menuVisible" class="menu-backdrop" @click="closeMenu" @contextmenu.prevent="closeMenu" />

    <!-- 底部悬浮控制条 -->
    <div class="floating-bar">
      <div class="zoom-group">
        <button class="zoom-btn" type="button" title="缩小" @click="zoomOut">−</button>
        <span class="zoom-value sd-mono">{{ zoomLabel }}</span>
        <button class="zoom-btn" type="button" title="放大" @click="zoomIn">+</button>
      </div>
      <span class="bar-divider" />
      <button class="zoom-btn wide" type="button" title="适配全部节点" @click="fitView">适配画布</button>
      <button class="zoom-btn wide" type="button" title="重置视口" @click="resetViewport">100%</button>
      <span v-if="store.saving" class="saving-hint">保存中…</span>
      <span v-else-if="store.staleCount > 0" class="stale-hint">{{ store.staleCount }} 个待重算</span>
    </div>
  </div>
</template>
