<script setup lang="ts">
/** 项目大厅：卡片网格、新建画布、重命名/删除。 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import StudioTopBar from '@/components/layout/StudioTopBar.vue'
import ProjectCard from '@/components/project/ProjectCard.vue'
import TemplateLibraryDialog from '@/components/canvas/TemplateLibraryDialog.vue'
import { useProjectsStore } from '@/stores/projects'
import type { ProjectListItem } from '@/types/project'

const router = useRouter()
const store = useProjectsStore()

const creating = ref(false)
const newProjectName = ref('')
const createDialogVisible = ref(false)
const submitting = ref(false)
const templateDialogOpen = ref(false)

const renameDialogVisible = ref(false)
const renameTarget = ref<ProjectListItem | null>(null)
const renameValue = ref('')

const isEmpty = computed(() => !store.loading && store.items.length === 0)

function openCreateDialog() {
  newProjectName.value = ''
  createDialogVisible.value = true
}

async function submitCreate() {
  const name = newProjectName.value.trim()
  if (!name) {
    ElMessage.warning('请输入项目名称')
    return
  }
  submitting.value = true
  try {
    const project = await store.createProject({ name })
    createDialogVisible.value = false
    ElMessage.success('画布已创建')
    store.rememberLastProject(project.id)
    await router.push({ name: 'canvas', params: { projectId: project.id } })
  } catch {
    // 错误已由 axios 拦截器统一提示
  } finally {
    submitting.value = false
  }
}

async function quickCreate() {
  creating.value = true
  try {
    const name = `未命名画布 ${store.items.length + 1}`
    const project = await store.createProject({ name })
    store.rememberLastProject(project.id)
    await router.push({ name: 'canvas', params: { projectId: project.id } })
  } catch {
    // ignore
  } finally {
    creating.value = false
  }
}

function openProject(project: ProjectListItem) {
  store.rememberLastProject(project.id)
  void router.push({ name: 'canvas', params: { projectId: project.id } })
}

function openRename(project: ProjectListItem) {
  renameTarget.value = project
  renameValue.value = project.name
  renameDialogVisible.value = true
}

async function submitRename() {
  const name = renameValue.value.trim()
  if (!name) {
    ElMessage.warning('名称不能为空')
    return
  }
  if (!renameTarget.value) return
  submitting.value = true
  try {
    await store.renameProject(renameTarget.value.id, name)
    renameDialogVisible.value = false
    ElMessage.success('已重命名')
  } catch {
    // ignore
  } finally {
    submitting.value = false
  }
}

async function confirmRemove(project: ProjectListItem) {
  try {
    await ElMessageBox.confirm(
      `确定删除项目「${project.name}」？画布内所有节点与连线将一并删除，且不可恢复。`,
      '删除项目',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await store.deleteProject(project.id)
    ElMessage.success('项目已删除')
  } catch {
    // ignore
  }
}

onMounted(() => {
  void store.fetchProjects().catch(() => undefined)
})

/** 模板新建项目后直接进入其画布。 */
function onTemplateProjectCreated(projectId: string) {
  void store.fetchProjects().catch(() => undefined)
  void router.push({ name: 'canvas', params: { projectId } })
}
</script>

<template>
  <div class="home-view">
    <StudioTopBar />

    <main class="workspace">
      <section class="hero">
        <div class="hero-text">
          <h1 class="hero-title">
            无限画布 · <span class="sd-gradient-text">AI 视频创作工作台</span>
          </h1>
          <p class="hero-desc">
            文本、图片、视频、音频、脚本五大节点自由连线成 DAG 工作流，上游改一下，下游自动重算。
          </p>
        </div>

        <div class="hero-actions">
          <el-button type="primary" size="large" :loading="creating" @click="quickCreate">
            + 新建空白画布
          </el-button>
          <el-button size="large" @click="templateDialogOpen = true">⊞ 从模板新建</el-button>
          <el-button size="large" @click="openCreateDialog">命名创建</el-button>
        </div>
      </section>

      <section class="toolbar">
        <div class="toolbar-left">
          <h2 class="section-title">我的项目</h2>
          <span class="count-badge">{{ store.items.length }}</span>
        </div>
        <div class="toolbar-right">
          <el-input
            v-model="store.keyword"
            class="search"
            placeholder="搜索项目名称 / 描述"
            clearable
          >
            <template #prefix>
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2">
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" stroke-linecap="round" />
              </svg>
            </template>
          </el-input>
          <el-button :loading="store.loading" @click="store.fetchProjects()">刷新</el-button>
        </div>
      </section>

      <div v-if="store.loading" class="grid">
        <el-skeleton v-for="index in 6" :key="index" animated class="skeleton-card">
          <template #template>
            <div class="skeleton-cover" />
            <el-skeleton-item variant="h3" style="width: 60%; margin-top: 12px" />
            <el-skeleton-item variant="text" style="width: 90%; margin-top: 8px" />
          </template>
        </el-skeleton>
      </div>

      <el-empty
        v-else-if="isEmpty"
        description="还没有项目，创建第一张无限画布开始创作吧"
        class="empty"
      >
        <el-button type="primary" @click="quickCreate">+ 新建空白画布</el-button>
      </el-empty>

      <div v-else-if="store.filteredItems.length === 0" class="empty">
        <el-empty description="没有匹配的项目">
          <el-button @click="store.keyword = ''">清空搜索</el-button>
        </el-empty>
      </div>

      <div v-else class="grid">
        <ProjectCard
          v-for="project in store.filteredItems"
          :key="project.id"
          :project="project"
          @open="openProject"
          @rename="openRename"
          @remove="confirmRemove"
        />
      </div>
    </main>

    <el-dialog v-model="createDialogVisible" title="新建画布" width="420px">
      <el-form @submit.prevent="submitCreate">
        <el-form-item label="项目名称">
          <el-input
            v-model="newProjectName"
            placeholder="例如：悬疑反转短剧开场"
            maxlength="200"
            show-word-limit
            autofocus
            @keyup.enter="submitCreate"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCreate">创建并进入</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="renameDialogVisible" title="重命名项目" width="420px">
      <el-input
        v-model="renameValue"
        placeholder="输入新的项目名称"
        maxlength="200"
        show-word-limit
        @keyup.enter="submitRename"
      />
      <template #footer>
        <el-button @click="renameDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitRename">保存</el-button>
      </template>
    </el-dialog>

    <TemplateLibraryDialog
      v-model="templateDialogOpen"
      :project-id="null"
      @created="onTemplateProjectCreated"
    />
  </div>
</template>

<style scoped>
.home-view {
  min-height: 100vh;
  background:
    radial-gradient(circle at 12% -10%, var(--sd-hero-glow-primary), transparent 45%),
    radial-gradient(circle at 88% 0%, var(--sd-hero-glow-accent), transparent 40%),
    var(--sd-bg-root);
}

.workspace {
  max-width: 1440px;
  padding: var(--sd-space-8) var(--sd-space-6) var(--sd-space-8);
  margin: 0 auto;
}

.hero {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-6);
  align-items: flex-end;
  justify-content: space-between;
  padding-bottom: var(--sd-space-6);
}

.hero-title {
  font-size: 28px;
  font-weight: 700;
  letter-spacing: -0.4px;
}

.hero-desc {
  max-width: 620px;
  margin-top: var(--sd-space-2);
  font-size: 13px;
  color: var(--sd-text-secondary);
}

.hero-actions {
  display: flex;
  gap: var(--sd-space-2);
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-3);
  align-items: center;
  justify-content: space-between;
  padding: var(--sd-space-4) 0;
  border-top: 1px solid var(--sd-border-subtle);
}

.toolbar-left {
  display: flex;
  gap: var(--sd-space-2);
  align-items: center;
}

.section-title {
  font-size: 15px;
  font-weight: 600;
}

.count-badge {
  padding: 1px 8px;
  font-family: var(--sd-font-mono);
  font-size: 11px;
  color: var(--sd-text-secondary);
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-full);
}

.toolbar-right {
  display: flex;
  gap: var(--sd-space-2);
  align-items: center;
}

.search {
  width: 260px;
}

.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(276px, 1fr));
  gap: var(--sd-space-4);
  padding-top: var(--sd-space-2);
}

.skeleton-card {
  padding: var(--sd-space-3);
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-lg);
}

.skeleton-cover {
  width: 100%;
  aspect-ratio: 16 / 9;
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-md);
}

.empty {
  padding: var(--sd-space-8) 0;
}
</style>
