/**
 * 撤销 / 重做栈。
 *
 * 用法：`push(snapshot)` 记录一次可回退的画布状态；
 * `undo()` / `redo()` 返回目标快照（调用方负责写回图形状态）。
 *
 * 实现说明：历史条目是整份画布快照，用 `shallowRef` 避免 Vue 深度代理
 * 大量节点对象带来的性能开销与类型推断问题。
 */
import { computed, shallowRef } from 'vue'

export interface HistoryEntry<T> {
  label: string
  state: T
}

export function useUndoRedo<T>(limit = 50) {
  const past = shallowRef<HistoryEntry<T>[]>([])
  const future = shallowRef<HistoryEntry<T>[]>([])
  /** 最近一次已提交的状态，用于对比是否需要入栈 */
  let baseline: T | null = null

  const canUndo = computed(() => past.value.length > 0)
  const canRedo = computed(() => future.value.length > 0)
  const depth = computed(() => past.value.length)

  /** 记录一个状态（调用方应在**修改前**调用，传入旧状态）。 */
  function push(state: T, label = '编辑') {
    if (baseline !== null && JSON.stringify(state) === JSON.stringify(baseline)) {
      return
    }
    const next = [...past.value, { label, state }]
    past.value = next.length > limit ? next.slice(next.length - limit) : next
    future.value = []
    baseline = state
  }

  /** 撤销：返回上一个状态，并把当前状态压入 redo 栈。 */
  function undo(current: T): T | null {
    const stack = past.value
    if (stack.length === 0) return null
    const entry = stack[stack.length - 1]
    past.value = stack.slice(0, -1)
    future.value = [...future.value, { label: entry.label, state: current }]
    baseline = entry.state
    return entry.state
  }

  /** 重做：返回下一个状态，并压回 undo 栈。 */
  function redo(current: T): T | null {
    const stack = future.value
    if (stack.length === 0) return null
    const entry = stack[stack.length - 1]
    future.value = stack.slice(0, -1)
    past.value = [...past.value, { label: entry.label, state: current }]
    baseline = entry.state
    return entry.state
  }

  function reset() {
    past.value = []
    future.value = []
    baseline = null
  }

  return { past, future, canUndo, canRedo, depth, push, undo, redo, reset }
}
