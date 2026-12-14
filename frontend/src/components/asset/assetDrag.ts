/** 资产拖拽相关的共享常量与小工具（供 AssetCard 与 InfiniteCanvas 共用）。 */

/** 资产拖拽载荷的 MIME 类型 */
export const ASSET_DRAG_MIME = 'application/x-shortdram-asset'

export interface AssetDragPayload {
  assetId: string
  assetType: string
  name: string
  fileUrl: string | null
}

/** 从 drag 事件中解析资产载荷；无法解析时返回 null。 */
export function parseAssetDragPayload(event: DragEvent): AssetDragPayload | null {
  const raw = event.dataTransfer?.getData(ASSET_DRAG_MIME)
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as AssetDragPayload
    if (!parsed || typeof parsed.assetId !== 'string' || !parsed.assetId) return null
    return parsed
  } catch {
    return null
  }
}

/** 判断当前拖拽是否携带资产（部分浏览器 dragover 时无法读数据，用 types 探测）。 */
export function isAssetDrag(event: DragEvent): boolean {
  const types = event.dataTransfer?.types
  if (!types) return false
  return Array.from(types).includes(ASSET_DRAG_MIME)
}
