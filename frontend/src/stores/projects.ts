/** 项目状态管理（项目大厅）。 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { projectsApi } from '@/api/projects'
import type {
  Project,
  ProjectCreatePayload,
  ProjectListItem,
  ProjectUpdatePayload,
} from '@/types/project'

const LAST_PROJECT_KEY = 'shortdram:last-project-id'

export const useProjectsStore = defineStore('projects', () => {
  const items = ref<ProjectListItem[]>([])
  const loading = ref(false)
  const total = ref(0)
  const error = ref<string | null>(null)
  const keyword = ref('')

  /** 关键字过滤后的项目列表（前端即时筛选，避免每次输入都打接口）。 */
  const filteredItems = computed(() => {
    const q = keyword.value.trim().toLowerCase()
    if (!q) return items.value
    return items.value.filter((project) => {
      const haystack = `${project.name} ${project.description ?? ''}`.toLowerCase()
      return haystack.includes(q)
    })
  })

  const isEmpty = computed(() => !loading.value && filteredItems.value.length === 0)

  async function fetchProjects(limit = 100) {
    loading.value = true
    error.value = null
    try {
      const page = await projectsApi.list({ limit })
      items.value = page.items
      total.value = page.meta.total
    } catch (err) {
      error.value = err instanceof Error ? err.message : '加载项目失败'
      throw err
    } finally {
      loading.value = false
    }
  }

  async function createProject(payload: ProjectCreatePayload): Promise<Project> {
    const project = await projectsApi.create(payload)
    await fetchProjects()
    return project
  }

  async function renameProject(projectId: string, name: string): Promise<Project> {
    const updated = await projectsApi.update(projectId, { name } satisfies ProjectUpdatePayload)
    const target = items.value.find((item) => item.id === projectId)
    if (target) {
      target.name = updated.name
      target.updated_at = updated.updated_at
    }
    return updated
  }

  async function deleteProject(projectId: string): Promise<void> {
    await projectsApi.remove(projectId)
    items.value = items.value.filter((item) => item.id !== projectId)
    total.value = Math.max(0, total.value - 1)
    if (localStorage.getItem(LAST_PROJECT_KEY) === projectId) {
      localStorage.removeItem(LAST_PROJECT_KEY)
    }
  }

  function rememberLastProject(projectId: string) {
    localStorage.setItem(LAST_PROJECT_KEY, projectId)
  }

  function lastProjectId(): string | null {
    return localStorage.getItem(LAST_PROJECT_KEY)
  }

  return {
    items,
    loading,
    total,
    error,
    keyword,
    filteredItems,
    isEmpty,
    fetchProjects,
    createProject,
    renameProject,
    deleteProject,
    rememberLastProject,
    lastProjectId,
  }
})
