/**
 * 画布节点展开动作（v1.1-2）：脚本分镜展开 + 提示词展开。
 *
 * 从 `useInfiniteCanvas.ts` 抽出以控制单文件行数；
 * 两处都依赖 canvas store 与 assets store（勾选创建资产草稿时联动刷新）。
 */
import { ElMessage } from 'element-plus'

import { useAssetsStore } from '@/stores/assets'
import { useCanvasStore } from '@/stores/canvas'
import type { CanvasNode } from '@/types/canvas'

/** 脚本分镜一键铺画布。 */
export async function handleExpandScript(node: CanvasNode): Promise<void> {
  const store = useCanvasStore()
  const job = await store.expandScript(node.id, { create_video: true, create_audio: true })
  if (!job) return
  if (job.status === 'failed') {
    ElMessage.error(`一键展开失败：${job.error_message ?? '未知错误'}`)
    return
  }
  await store.refreshCanvas()
  const shots = (job.result?.shot_count as number | undefined) ?? 0
  ElMessage.success(`已展开 ${shots} 个镜头到画布`)
}

/** 提示词一键展开生图节点（v1.1-2）；可同时创建资产库草稿。 */
export async function handleExpandPrompts(
  node: CanvasNode,
  registerAssets = false,
): Promise<void> {
  const store = useCanvasStore()
  const job = await store.expandPrompts(node.id, { register_assets: registerAssets })
  if (!job) return
  if (job.status === 'failed') {
    ElMessage.error(`一键展开失败：${job.error_message ?? '未知错误'}`)
    return
  }
  await store.refreshCanvas()
  const count = (job.result?.item_count as number | undefined) ?? 0
  const registered = (job.result?.registered_assets as number | undefined) ?? 0
  if (registerAssets && registered > 0) {
    const assetsStore = useAssetsStore()
    await assetsStore.fetchAssets(store.projectId ?? undefined).catch(() => undefined)
    ElMessage.success(`已展开 ${count} 个生图节点，并创建 ${registered} 个资产草稿`)
  } else {
    ElMessage.success(`已展开 ${count} 个生图节点`)
  }
}
