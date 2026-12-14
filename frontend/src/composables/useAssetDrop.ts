/**
 * 资产拖入画布的落位处理（v1.1-1）。
 *
 * 从 `useInfiniteCanvas.ts` 独立出来，既控制单文件行数，
 * 也让「拖拽 → 坐标换算 → 建节点」这条链路可单独测试与演进。
 */
import { ElMessage } from 'element-plus'
import type { Ref } from 'vue'

import { isAssetDrag, parseAssetDragPayload } from '@/components/asset/assetDrag'
import { useAssetsStore } from '@/stores/assets'
import { useCanvasStore } from '@/stores/canvas'

/** Vue Flow 提供的屏幕坐标 → 画布坐标换算函数 */
export type ProjectFn = (position: { x: number; y: number }) => { x: number; y: number }

export function useAssetDrop(wrapper: Ref<HTMLElement | null>, project: ProjectFn) {
  const store = useCanvasStore()
  const assetsStore = useAssetsStore()

  /** dragover：接受资产拖拽（必须 preventDefault 才能触发 drop）。 */
  function onDragOver(event: DragEvent) {
    if (!isAssetDrag(event)) return
    event.preventDefault()
    if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
  }

  /** drop：把资产放到鼠标所在画布坐标。 */
  async function onDrop(event: DragEvent) {
    if (!isAssetDrag(event)) return
    event.preventDefault()

    const payload = parseAssetDragPayload(event)
    if (!payload) {
      ElMessage.warning('无法识别拖入的资产')
      return
    }

    const bounds = wrapper.value?.getBoundingClientRect()
    if (!bounds) return

    // 屏幕坐标（相对画布容器）→ 画布坐标
    const screen = {
      x: event.clientX - bounds.left,
      y: event.clientY - bounds.top,
    }
    const flowPoint = project(screen)

    const node = await store.addNodeFromAsset(payload.assetId, {
      x: flowPoint.x - 150, // 让节点大致居中于落点
      y: flowPoint.y - 60,
    }, payload.name)
    if (node) {
      ElMessage.success(`已将「${payload.name}」放入画布`)
      // 画布侧收录后同步刷新资产库，保证两侧状态一致
      void assetsStore.fetchAssets(store.projectId ?? undefined).catch(() => undefined)
    }
  }

  /** 点击卡片「放入画布」：放在视口中心。 */
  async function placeAssetAtCenter(assetId: string, name: string) {
    const bounds = wrapper.value?.getBoundingClientRect()
    const centerScreen = {
      x: bounds ? bounds.width / 2 : 400,
      y: bounds ? bounds.height / 2 : 300,
    }
    const flowPoint = project(centerScreen)
    const node = await store.addNodeFromAsset(
      assetId,
      { x: flowPoint.x - 150, y: flowPoint.y - 60 },
      name,
    )
    if (node) {
      ElMessage.success(`已将「${name}」放入画布`)
      void assetsStore.fetchAssets(store.projectId ?? undefined).catch(() => undefined)
    }
  }

  return { onDragOver, onDrop, placeAssetAtCenter }
}
