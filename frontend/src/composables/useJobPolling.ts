/**
 * Job 轮询：按固定间隔查询任务状态，终结后自动停止并回调。
 *
 * 设计：
 * - 用 Map 管理多个并发轮询（同节点互斥、不同节点可并行）；
 * - 支持取消（停止定时器 + 调 cancel 接口）；
 * - 组件卸载时统一清理，避免内存泄漏与「幽灵请求」。
 */
import { onScopeDispose, reactive } from 'vue'

import { jobsApi } from '@/api/nodeRun'
import { isTerminal, type Job, type JobStatus } from '@/types/job'

export interface JobPollState {
  jobId: string | null
  status: JobStatus
  progress: number
  stage: string
  error: string | null
  running: boolean
}

export interface PollOptions {
  /** 轮询间隔（毫秒），默认 700ms */
  interval?: number
  /** 超时（毫秒），默认 5 分钟 */
  timeout?: number
  /** 每次状态变化回调 */
  onUpdate?: (job: Job) => void
  /** 任务终结回调（成功/失败/取消都会触发） */
  onFinish?: (job: Job) => void
}

const DEFAULT_INTERVAL = 700
const DEFAULT_TIMEOUT = 5 * 60 * 1000

/** 节点 ID -> 轮询状态（供多个节点同时运行时共享） */
const pollStates = reactive<Record<string, JobPollState>>({})

function ensureState(key: string): JobPollState {
  if (!pollStates[key]) {
    pollStates[key] = {
      jobId: null,
      status: 'pending',
      progress: 0,
      stage: '',
      error: null,
      running: false,
    }
  }
  return pollStates[key]
}

/** 活动轮询登记表：key -> 定时器 */
const timers = new Map<string, ReturnType<typeof setTimeout>>()

export function useJobPolling() {
  /** 开始轮询某个任务，绑定到指定 key（通常是 nodeId）。 */
  function start(key: string, job: Job, options: PollOptions = {}) {
    const interval = options.interval ?? DEFAULT_INTERVAL
    const timeout = options.timeout ?? DEFAULT_TIMEOUT
    const state = ensureState(key)

    // 先清掉该 key 上已有的轮询
    stop(key)

    state.jobId = job.id
    state.status = job.status
    state.progress = job.progress
    state.error = job.error_message
    state.running = !isTerminal(job.status)

    const startedAt = Date.now()

    const tick = async () => {
      // 超时保护
      if (Date.now() - startedAt > timeout) {
        state.running = false
        state.error = '任务轮询超时'
        timers.delete(key)
        return
      }

      try {
        const latest = await jobsApi.get(job.id)
        state.status = latest.status
        state.progress = latest.progress
        state.error = latest.error_message
        state.stage =
          typeof latest.result?.stage === 'string' ? (latest.result.stage as string) : ''

        options.onUpdate?.(latest)

        if (isTerminal(latest.status)) {
          state.running = false
          timers.delete(key)
          options.onFinish?.(latest)
          return
        }
      } catch {
        // 单次失败不终止轮询（后端可能重启），由超时兜底
      }

      if (timers.has(key)) return
      timers.set(
        key,
        setTimeout(() => {
          void tick()
        }, interval),
      )
    }

    void tick()
  }

  /** 停止某个 key 的轮询（不调后端取消）。 */
  function stop(key: string) {
    const timer = timers.get(key)
    if (timer !== undefined) {
      clearTimeout(timer)
      timers.delete(key)
    }
    const state = pollStates[key]
    if (state) state.running = false
  }

  /** 停止轮询并请求后端取消任务。 */
  async function cancel(key: string) {
    const state = pollStates[key]
    if (!state?.jobId) return
    try {
      await jobsApi.cancel(state.jobId)
    } catch {
      // 任务可能已终结，忽略
    }
    stop(key)
  }

  function stateOf(key: string): JobPollState {
    return ensureState(key)
  }

  onScopeDispose(() => {
    for (const key of [...timers.keys()]) stop(key)
  })

  return { start, stop, cancel, stateOf, pollStates }
}
