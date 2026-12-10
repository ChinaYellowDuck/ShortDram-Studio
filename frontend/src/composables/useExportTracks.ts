/**
 * 导出轨道的本地排序与预览逻辑。
 *
 * 拖拽使用原生 HTML5 drag 事件，避免引入额外依赖（体积与样式一致性好）。
 */
import { computed, ref } from 'vue'

import type { ExportCandidate, TrackItem } from '@/types/export'
import { trackKeyOf } from '@/types/export'

export interface DragState {
  key: string | null
  overKey: string | null
}

export function useExportTracks(kind: 'video' | 'audio') {
  const items = ref<TrackItem[]>([])
  const drag = ref<DragState>({ key: null, overKey: null })

  const totalDurationMs = computed(() =>
    items.value.reduce((sum, item) => sum + Math.max(0, item.duration_ms), 0),
  )

  /** 用新候选列表覆盖（首次加载或刷新时调用）。 */
  function reset(candidates: ExportCandidate[]) {
    items.value = candidates.map((candidate) => ({
      ...candidate,
      trackKey: trackKeyOf(candidate),
    }))
    drag.value = { key: null, overKey: null }
  }

  function onDragStart(item: TrackItem) {
    drag.value = { ...drag.value, key: item.trackKey }
  }

  function onDragOver(item: TrackItem) {
    if (drag.value.key === null) return
    drag.value = { ...drag.value, overKey: item.trackKey }
  }

  function onDragEnd() {
    drag.value = { key: null, overKey: null }
  }

  /** 放下：把拖拽项移动到目标项位置。 */
  function onDrop(target: TrackItem) {
    const sourceKey = drag.value.key
    drag.value = { key: null, overKey: null }
    if (!sourceKey || sourceKey === target.trackKey) return

    const list = [...items.value]
    const fromIndex = list.findIndex((entry) => entry.trackKey === sourceKey)
    const toIndex = list.findIndex((entry) => entry.trackKey === target.trackKey)
    if (fromIndex < 0 || toIndex < 0) return

    const [moved] = list.splice(fromIndex, 1)
    list.splice(toIndex, 0, moved)
    items.value = list
  }

  /** 直接上下移动（键盘/按钮操作，无障碍友好）。 */
  function move(index: number, delta: -1 | 1) {
    const target = index + delta
    if (target < 0 || target >= items.value.length) return
    const list = [...items.value]
    const [moved] = list.splice(index, 1)
    list.splice(target, 0, moved)
    items.value = list
  }

  function remove(key: string) {
    items.value = items.value.filter((item) => item.trackKey !== key)
  }

  function nodeIds(): string[] {
    return items.value.map((item) => item.node_id)
  }

  return {
    kind,
    items,
    drag,
    totalDurationMs,
    reset,
    onDragStart,
    onDragOver,
    onDragEnd,
    onDrop,
    move,
    remove,
    nodeIds,
  }
}
