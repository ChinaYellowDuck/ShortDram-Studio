<script setup lang="ts">
/**
 * 全局资产库页面（跨项目资产管理，v1.1-1）。
 *
 * 复用 StudioTopBar / AssetCard / AssetEditDialog；
 * 支持按作用域、类型与关键词管理全部资产。
 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import AssetCard from '@/components/asset/AssetCard.vue'
import AssetEditDialog from '@/components/asset/AssetEditDialog.vue'
import StudioTopBar from '@/components/layout/StudioTopBar.vue'
import { useAssetsStore, type AssetFilterType } from '@/stores/assets'
import { useProjectsStore } from '@/stores/projects'
import type { Asset } from '@/types/asset'
import { ASSET_TYPE_LABELS } from '@/types/asset'

const store = useAssetsStore()
const projectsStore = useProjectsStore()

const editDialogOpen = ref(false)
const editingAsset = ref<Asset | null>(null)
const activeProjectId = ref<string | null>(null)

const typePills: { value: AssetFilterType; label: string }[] = [
  { value: 'all', label: '全部类型' },
  { value: 'character', label: ASSET_TYPE_LABELS.character },
  { value: 'scene', label: ASSET_TYPE_LABELS.scene },
  { value: 'prop', label: ASSET_TYPE_LABELS.prop },
  { value: 'audio', label: ASSET_TYPE_LABELS.audio },
]

const scopeOptions = [
  { value: 'all' as const, label: '全部' },
  { value: 'project' as const, label: '项目资产' },
  { value: 'global' as const, label: '全局资产' },
]

const projectNameById = computed(() => {
  const map = new Map<string, string>()
  for (const project of projectsStore.items) map.set(project.id, project.name)
  return map
})

const stats = computed(() => ({
  total: store.items.length,
  global: store.items.filter((item) => item.project_id === null).length,
  characters: store.items.filter((item) => item.asset_type === 'character').length,
}))

function ownerLabel(asset: Asset): string {
  if (asset.project_id === null) return '全局复用'
  return projectNameById.value.get(asset.project_id) ?? '未知项目'
}

async function refresh() {
  try {
    await store.fetchAssets(activeProjectId.value)
  } catch {
    // 拦截器已提示
  }
}

function openUpload() {
  editingAsset.value = null
  editDialogOpen.value = true
}

function openEdit(asset: Asset) {
  editingAsset.value = asset
  editDialogOpen.value = true
}

async function removeAsset(asset: Asset) {
  try {
    await ElMessageBox.confirm(`确定删除资产「${asset.name}」？`, '删除资产', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await store.deleteAsset(asset.id)
    ElMessage.success('资产已删除')
  } catch {
    // 拦截器已提示
  }
}

onMounted(async () => {
  await Promise.all([
    projectsStore.fetchProjects().catch(() => undefined),
    refresh(),
  ])
})
</script>

<template>
  <div class="assets-view">
    <StudioTopBar />

    <main class="workspace">
      <section class="page-head">
        <div>
          <h1 class="page-title">资产库</h1>
          <p class="page-desc">
            管理跨项目复用的角色、场景、道具与音频。视觉锚点会自动注入引用该资产的节点提示词，保证跨镜头一致性。
          </p>
        </div>
        <el-button type="primary" @click="openUpload">+ 上传资产</el-button>
      </section>

      <section class="stats-row">
        <span class="stat-chip">共 <b>{{ stats.total }}</b> 个资产</span>
        <span class="stat-chip">全局 <b>{{ stats.global }}</b></span>
        <span class="stat-chip">角色 <b>{{ stats.characters }}</b></span>
      </section>

      <section class="toolbar">
        <el-input
          v-model="store.keyword"
          class="search"
          placeholder="搜索名称 / 描述 / 视觉锚点"
          clearable
        />
        <div class="scope-group">
          <button
            v-for="option in scopeOptions"
            :key="option.value"
            class="scope-btn"
            :class="{ 'is-active': store.scope === option.value }"
            type="button"
            @click="store.scope = option.value"
          >
            {{ option.label }}
          </button>
        </div>
      </section>

      <section class="type-row">
        <button
          v-for="pill in typePills"
          :key="pill.value"
          class="pill"
          :class="{ 'is-active': store.filterType === pill.value }"
          type="button"
          @click="store.filterType = pill.value"
        >
          {{ pill.label }}
        </button>
      </section>

      <el-skeleton v-if="store.loading" :rows="5" animated />

      <el-empty
        v-else-if="store.isEmpty"
        :description="store.items.length === 0 ? '还没有资产，点击右上角上传第一个' : '没有匹配的资产'"
      >
        <el-button type="primary" @click="openUpload">+ 上传资产</el-button>
      </el-empty>

      <div v-else class="asset-grid">
        <div v-for="asset in store.filteredItems" :key="asset.id" class="asset-wrap">
          <AssetCard :asset="asset" @edit="openEdit" @remove="removeAsset" />
          <p class="owner-line">
            <span class="owner-tag" :class="{ 'is-global': asset.project_id === null }">
              {{ ownerLabel(asset) }}
            </span>
          </p>
        </div>
      </div>
    </main>

    <AssetEditDialog
      v-model="editDialogOpen"
      :asset="editingAsset"
      :project-id="activeProjectId"
      @saved="refresh"
    />
  </div>
</template>

<style scoped>
.assets-view {
  min-height: 100vh;
  background:
    radial-gradient(circle at 12% -8%, var(--sd-hero-glow-accent), transparent 42%),
    var(--sd-bg-root);
}

.workspace {
  max-width: 1440px;
  padding: var(--sd-space-8) var(--sd-space-6);
  margin: 0 auto;
}

.page-head {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-4);
  align-items: flex-end;
  justify-content: space-between;
}

.page-title {
  font-size: 24px;
  font-weight: 700;
}

.page-desc {
  max-width: 680px;
  margin-top: var(--sd-space-2);
  font-size: 13px;
  line-height: 1.6;
  color: var(--sd-text-secondary);
}

.stats-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-2);
  margin-top: var(--sd-space-5);
}

.stat-chip {
  padding: 3px 12px;
  font-size: 11px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
}

.stat-chip b {
  font-family: var(--sd-font-mono);
  color: var(--sd-text-primary);
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-3);
  align-items: center;
  padding: var(--sd-space-4) 0 var(--sd-space-2);
  margin-top: var(--sd-space-3);
  border-top: 1px solid var(--sd-border-subtle);
}

.search {
  width: 300px;
}

.scope-group {
  display: flex;
  gap: 4px;
}

.scope-btn {
  padding: 5px 12px;
  font-size: 12px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.scope-btn:hover {
  color: var(--sd-text-primary);
}

.scope-btn.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border-md);
}

.type-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding-bottom: var(--sd-space-4);
}

.pill {
  padding: 3px 10px;
  font-size: 11px;
  color: var(--sd-text-tertiary);
  cursor: pointer;
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
}

.pill:hover {
  color: var(--sd-text-primary);
}

.pill.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border-md);
}

.asset-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: var(--sd-space-3);
}

.asset-wrap {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.owner-line {
  display: flex;
  justify-content: flex-end;
}

.owner-tag {
  padding: 1px 7px;
  font-size: 9px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-panel);
  border-radius: var(--sd-radius-full);
}

.owner-tag.is-global {
  color: var(--sd-accent);
}
</style>
