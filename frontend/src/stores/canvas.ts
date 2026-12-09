/**
 * 画布状态管理。
 *
 * M1 阶段：保存当前项目信息与视口（供 CanvasView 占位与路由衔接使用）。
 * M2 起：在此扩展节点/连线集合、撤销重做栈与防抖同步后端。
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { projectsApi } from '@/api/projects'
import type { Viewport } from '@/types/project'

export const DEFAULT_VIEWPORT: Viewport = { x: 0, y: 0, zoom: 1 }

export const useCanvasStore = defineStore('canvas', () => {
  const projectId = ref<string | null>(null)
  const projectName = ref('')
  const viewport = ref<Viewport>({ ...DEFAULT_VIEWPORT })
  const loading = ref(false)

  async function loadProject(id: string) {
    loading.value = true
    try {
      const project = await projectsApi.get(id)
      projectId.value = project.id
      projectName.value = project.name
      viewport.value = {
        x: project.viewport?.x ?? 0,
        y: project.viewport?.y ?? 0,
        zoom: project.viewport?.zoom ?? 1,
      }
      return project
    } finally {
      loading.value = false
    }
  }

  function setViewport(next: Viewport) {
    viewport.value = { ...next }
  }

  async function persistViewport() {
    if (!projectId.value) return
    await projectsApi.updateViewport(projectId.value, viewport.value)
  }

  function reset() {
    projectId.value = null
    projectName.value = ''
    viewport.value = { ...DEFAULT_VIEWPORT }
  }

  return {
    projectId,
    projectName,
    viewport,
    loading,
    loadProject,
    setViewport,
    persistViewport,
    reset,
  }
})
