/**
 * 防抖任务调度：把高频操作（拖拽结束、参数编辑）合并成一次网络请求。
 */
import { onScopeDispose, ref } from 'vue'

export function useDebouncedTask<T extends unknown[]>(
  task: (...args: T) => void | Promise<void>,
  delay = 600,
) {
  const pending = ref(false)
  let timer: ReturnType<typeof setTimeout> | null = null
  let latestArgs: T | null = null

  function cancel() {
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
    latestArgs = null
    pending.value = false
  }

  /** 调度一次执行；delay 内的多次调用只保留最后一次参数。 */
  function schedule(...args: T) {
    latestArgs = args
    pending.value = true
    if (timer !== null) clearTimeout(timer)
    timer = setTimeout(() => {
      timer = null
      const args2 = latestArgs
      latestArgs = null
      pending.value = false
      if (args2) void task(...args2)
    }, delay)
  }

  /** 立即执行挂起的任务（例如离开画布前）。 */
  async function flush() {
    if (timer === null && !latestArgs) return
    if (timer !== null) {
      clearTimeout(timer)
      timer = null
    }
    const args = latestArgs
    latestArgs = null
    pending.value = false
    if (args) await task(...args)
  }

  onScopeDispose(cancel)

  return { pending, schedule, flush, cancel }
}
