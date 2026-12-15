/**
 * 属性抽屉里的执行动作（运行 / 局部重算 / 展开分镜 / 取消）。
 *
 * 从 PropertyDrawer.vue 抽出，控制单文件行数。
 */
import { ElMessage } from 'element-plus'
import { computed, type Ref } from 'vue'

import { useJobPolling } from '@/composables/useJobPolling'
import { useAssetsStore } from '@/stores/assets'
import { useCanvasStore } from '@/stores/canvas'
import type { CanvasNode } from '@/types/canvas'

export function useDrawerExecution(node: Ref<CanvasNode | null>) {
  const store = useCanvasStore()
  const polling = useJobPolling()

  const runState = computed(() =>
    node.value
      ? polling.stateOf(`node:${node.value.id}`)
      : { status: 'pending' as const, progress: 0, stage: '', error: null, running: false },
  )

  async function runSelectedNode() {
    const current = node.value
    if (!current) return
    const job = await store.runNode(current.id)
    if (!job) return
    polling.start(`node:${current.id}`, job, {
      onFinish: async (latest) => {
        await store.refreshCanvas()
        if (latest.status === 'success') {
          ElMessage.success('执行完成，已生成新版本')
        } else if (latest.status === 'failed') {
          ElMessage.error(`执行失败：${latest.error_message ?? '未知错误'}`)
        }
      },
    })
  }

  async function runSelectedDownstream() {
    const current = node.value
    if (!current) return
    const job = await store.runDownstream(current.id, true)
    if (!job) return
    ElMessage.info('已提交局部重算')
    polling.start(`node:${current.id}:downstream`, job, {
      onFinish: async (latest) => {
        await store.refreshCanvas()
        if (latest.status === 'success') {
          const total = (latest.result?.total as number | undefined) ?? 0
          ElMessage.success(`局部重算完成，共 ${total} 个节点`)
        } else if (latest.status === 'failed') {
          ElMessage.error(`局部重算失败：${latest.error_message ?? '未知错误'}`)
        }
      },
    })
  }

  async function expandSelectedScript() {
    const current = node.value
    if (!current) return
    const job = await store.expandScript(current.id, { create_video: true, create_audio: true })
    if (!job) return
    if (job.status === 'failed') {
      ElMessage.error(`一键展开失败：${job.error_message ?? '未知错误'}`)
      return
    }
    await store.refreshCanvas()
    const shots = (job.result?.shot_count as number | undefined) ?? 0
    ElMessage.success(`已展开 ${shots} 个镜头`)
  }

  async function expandSelectedPrompts(registerAssets = false) {
    const current = node.value
    if (!current) return
    const job = await store.expandPrompts(current.id, { register_assets: registerAssets })
    if (!job) return
    if (job.status === 'failed') {
      ElMessage.error(`一键展开失败：${job.error_message ?? '未知错误'}`)
      return
    }
    await store.refreshCanvas()
    const count = (job.result?.item_count as number | undefined) ?? 0
    const registered = (job.result?.registered_assets as number | undefined) ?? 0
    if (registerAssets && registered > 0) {
      // 联动刷新资产库，画布左侧资产抽屉立即可见新草稿
      const assetsStore = useAssetsStore()
      await assetsStore.fetchAssets(store.projectId ?? undefined).catch(() => undefined)
      ElMessage.success(`已展开 ${count} 个生图节点，并创建 ${registered} 个资产草稿`)
    } else {
      ElMessage.success(`已展开 ${count} 个生图节点`)
    }
  }

  async function cancelSelectedRun() {
    const current = node.value
    if (!current) return
    await polling.cancel(`node:${current.id}`)
    ElMessage.info('已请求取消')
  }

  return {
    runState,
    runSelectedNode,
    runSelectedDownstream,
    expandSelectedScript,
    expandSelectedPrompts,
    cancelSelectedRun,
  }
}
