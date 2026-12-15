<script setup lang="ts">
/** 模型配置页：四类多模态模型 CRUD、设为默认、API Key 加密脱敏。 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, ref } from 'vue'

import StudioTopBar from '@/components/layout/StudioTopBar.vue'
import ProviderConfigCard from '@/components/provider/ProviderConfigCard.vue'
import ProviderFormDialog from '@/components/provider/ProviderFormDialog.vue'
import { useProvidersStore } from '@/stores/providers'
import {
  CATEGORY_ICONS,
  CATEGORY_LABELS,
  PROVIDER_CATEGORIES,
  type ProviderCategory,
  type ProviderConfig,
} from '@/types/provider'

const store = useProvidersStore()

const activeCategory = ref<ProviderCategory>('text')
const dialogVisible = ref(false)
const editing = ref<ProviderConfig | null>(null)

const activeConfigs = computed(() => store.grouped[activeCategory.value])

function openCreate() {
  editing.value = null
  dialogVisible.value = true
}

function openEdit(config: ProviderConfig) {
  editing.value = config
  dialogVisible.value = true
}

async function setDefault(config: ProviderConfig) {
  try {
    await store.setDefault(config.id)
    ElMessage.success(`已将「${config.name}」设为${CATEGORY_LABELS[activeCategory.value]}默认`)
  } catch {
    // ignore
  }
}

async function removeConfig(config: ProviderConfig) {
  try {
    await ElMessageBox.confirm(`确定删除配置「${config.name}」？`, '删除模型配置', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await store.removeConfig(config.id)
    ElMessage.success('已删除')
  } catch {
    // ignore
  }
}

async function seedMock() {
  try {
    await store.seedMockDefaults()
    ElMessage.success('已初始化四类 mock 默认模型')
  } catch {
    // ignore
  }
}

onMounted(async () => {
  await Promise.all([
    store.fetchCatalog().catch(() => undefined),
    store.fetchConfigs().catch(() => undefined),
  ])
})
</script>

<template>
  <div class="providers-view">
    <StudioTopBar />

    <main class="workspace">
      <section class="page-head">
        <div>
          <h1 class="page-title">模型配置</h1>
          <p class="page-desc">
            为文本 / 图片 / 视频 / 音频四类节点配置供应商。API Key 将使用 Fernet 加密落盘，界面仅显示脱敏结果。
          </p>
        </div>
        <div class="head-actions">
          <el-button @click="seedMock">初始化 Mock 默认</el-button>
          <el-button type="primary" @click="openCreate">+ 新建配置</el-button>
        </div>
      </section>

      <el-alert
        v-if="store.missingCategories.length > 0"
        type="warning"
        :closable="false"
        show-icon
        class="missing-alert"
        :title="`以下类别尚未设置默认模型：${store.missingCategories.map((c) => CATEGORY_LABELS[c]).join('、')}`"
      >
        <template #default>
          <span class="alert-body">
            点击「初始化 Mock 默认」即可零 Key 体验全链路生成。
          </span>
        </template>
      </el-alert>

      <section class="category-tabs">
        <button
          v-for="category in PROVIDER_CATEGORIES"
          :key="category"
          class="category-tab"
          :class="{ 'is-active': activeCategory === category }"
          type="button"
          @click="activeCategory = category"
        >
          <span class="tab-icon">{{ CATEGORY_ICONS[category] }}</span>
          <span class="tab-label">{{ CATEGORY_LABELS[category] }}</span>
          <span class="tab-count">
            {{ store.grouped[category].length }}
          </span>
          <i
            v-if="store.grouped[category].some((c) => c.is_default)"
            class="tab-default-dot"
            title="已设置默认"
          />
        </button>
      </section>

      <div v-if="store.loading" class="config-grid">
        <el-skeleton v-for="index in 3" :key="index" animated class="config-skeleton">
          <template #template>
            <el-skeleton-item variant="h3" style="width: 40%" />
            <el-skeleton-item variant="text" style="width: 80%; margin-top: 12px" />
            <el-skeleton-item variant="text" style="width: 60%; margin-top: 8px" />
          </template>
        </el-skeleton>
      </div>

      <el-empty
        v-else-if="activeConfigs.length === 0"
        :description="`尚未配置${CATEGORY_LABELS[activeCategory]}`"
      >
        <el-button type="primary" @click="openCreate">+ 新建配置</el-button>
      </el-empty>

      <div v-else class="config-grid">
        <ProviderConfigCard
          v-for="config in activeConfigs"
          :key="config.id"
          :config="config"
          @edit="openEdit"
          @set-default="setDefault"
          @remove="removeConfig"
        />
      </div>
    </main>

    <ProviderFormDialog
      v-model="dialogVisible"
      :category="activeCategory"
      :editing="editing"
      @saved="store.fetchConfigs()"
    />
  </div>
</template>

<style scoped>
.providers-view {
  min-height: 100vh;
  background:
    radial-gradient(circle at 85% -5%, var(--sd-hero-glow-primary), transparent 42%),
    var(--sd-bg-root);
}

.workspace {
  max-width: 1240px;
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
  max-width: 640px;
  margin-top: var(--sd-space-2);
  font-size: 13px;
  color: var(--sd-text-secondary);
}

.head-actions {
  display: flex;
  gap: var(--sd-space-2);
}

.missing-alert {
  margin-top: var(--sd-space-5);
  border-radius: var(--sd-radius-md);
}

.alert-body {
  font-size: 12px;
}

.category-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sd-space-2);
  margin: var(--sd-space-6) 0 var(--sd-space-4);
}

.category-tab {
  position: relative;
  display: flex;
  gap: 6px;
  align-items: center;
  padding: 7px 14px;
  font-size: 13px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.category-tab:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-border-strong);
}

.category-tab.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border-strong);
}

.tab-icon {
  font-size: 13px;
}

.tab-count {
  padding: 0 6px;
  font-family: var(--sd-font-mono);
  font-size: 10px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-full);
}

.tab-default-dot {
  position: absolute;
  top: 5px;
  right: 6px;
  width: 5px;
  height: 5px;
  background-color: var(--sd-success);
  border-radius: 50%;
}

.config-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--sd-space-4);
}

.config-skeleton {
  padding: var(--sd-space-4);
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-lg);
}

</style>
