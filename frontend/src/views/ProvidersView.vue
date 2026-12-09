<script setup lang="ts">
/** 模型配置页：四类多模态模型 CRUD、设为默认、API Key 加密脱敏。 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, onMounted, reactive, ref } from 'vue'

import StudioTopBar from '@/components/layout/StudioTopBar.vue'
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
const submitting = ref(false)
const editingId = ref<string | null>(null)

const form = reactive({
  name: '',
  provider: 'mock',
  model_name: '',
  base_url: '',
  api_key: '',
  is_default: false,
  enabled: true,
})

const activeConfigs = computed(() => store.grouped[activeCategory.value])
const availableProviders = computed(() =>
  store.catalog.filter((item) => item.categories.includes(activeCategory.value)),
)
const selectedProviderMeta = computed(() =>
  store.catalog.find((item) => item.provider === form.provider),
)

function resetForm() {
  form.name = ''
  form.provider = availableProviders.value[0]?.provider ?? 'mock'
  form.model_name = ''
  form.base_url = ''
  form.api_key = ''
  form.is_default = false
  form.enabled = true
}

function openCreate() {
  editingId.value = null
  resetForm()
  const meta = availableProviders.value[0]
  if (meta?.default_base_url) form.base_url = meta.default_base_url
  dialogVisible.value = true
}

function openEdit(config: ProviderConfig) {
  editingId.value = config.id
  form.name = config.name
  form.provider = config.provider
  form.model_name = config.model_name ?? ''
  form.base_url = config.base_url ?? ''
  form.api_key = ''
  form.is_default = config.is_default
  form.enabled = config.enabled
  dialogVisible.value = true
}

function onProviderChange(provider: string) {
  const meta = store.catalogFor(provider)
  if (meta?.default_base_url) form.base_url = meta.default_base_url
}

async function submitForm() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写配置名称')
    return
  }
  submitting.value = true
  try {
    if (editingId.value) {
      await store.updateConfig(editingId.value, {
        name: form.name.trim(),
        provider: form.provider,
        model_name: form.model_name || null,
        base_url: form.base_url || null,
        // 留空表示不修改已有 Key
        ...(form.api_key ? { api_key: form.api_key } : {}),
        is_default: form.is_default,
        enabled: form.enabled,
      })
      ElMessage.success('配置已更新')
    } else {
      await store.createConfig({
        name: form.name.trim(),
        category: activeCategory.value,
        provider: form.provider,
        model_name: form.model_name || null,
        base_url: form.base_url || null,
        api_key: form.api_key || null,
        is_default: form.is_default,
        enabled: form.enabled,
      })
      ElMessage.success('配置已创建')
    }
    dialogVisible.value = false
  } catch {
    // 拦截器已提示
  } finally {
    submitting.value = false
  }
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
        <article
          v-for="config in activeConfigs"
          :key="config.id"
          class="config-card"
          :class="{ 'is-default': config.is_default, 'is-disabled': !config.enabled }"
        >
          <header class="card-head">
            <div class="card-title-wrap">
              <h3 class="card-title">{{ config.name }}</h3>
              <div class="card-badges">
                <span class="badge provider-badge">{{ config.provider }}</span>
                <span v-if="config.is_default" class="badge default-badge">默认</span>
                <span v-if="!config.enabled" class="badge disabled-badge">已停用</span>
              </div>
            </div>
          </header>

          <dl class="card-meta">
            <div class="meta-row">
              <dt>模型</dt>
              <dd class="sd-mono">{{ config.model_name || '—' }}</dd>
            </div>
            <div class="meta-row">
              <dt>Base URL</dt>
              <dd class="sd-mono ellipsis" :title="config.base_url ?? ''">
                {{ config.base_url || '默认' }}
              </dd>
            </div>
            <div class="meta-row">
              <dt>API Key</dt>
              <dd class="sd-mono">
                <template v-if="config.has_api_key">
                  <span class="key-masked">{{ config.api_key_masked }}</span>
                  <span class="key-secure" title="已加密存储">🔒</span>
                </template>
                <span v-else class="key-empty">未设置（无需 Key）</span>
              </dd>
            </div>
          </dl>

          <footer class="card-actions">
            <el-button size="small" @click="openEdit(config)">编辑</el-button>
            <el-button
              size="small"
              :disabled="config.is_default"
              @click="setDefault(config)"
            >
              设为默认
            </el-button>
            <el-button size="small" type="danger" plain @click="removeConfig(config)">
              删除
            </el-button>
          </footer>
        </article>
      </div>
    </main>

    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? '编辑模型配置' : `新建${CATEGORY_LABELS[activeCategory]}`"
      width="520px"
    >
      <el-form label-position="top" @submit.prevent="submitForm">
        <el-form-item label="配置名称" required>
          <el-input v-model="form.name" placeholder="例如：OpenAI GPT-4o" maxlength="120" />
        </el-form-item>

        <el-form-item label="供应商">
          <el-select
            v-model="form.provider"
            placeholder="选择供应商"
            style="width: 100%"
            @change="onProviderChange"
          >
            <el-option
              v-for="item in availableProviders"
              :key="item.provider"
              :label="item.label"
              :value="item.provider"
            >
              <div class="option-row">
                <span>{{ item.label }}</span>
                <span v-if="!item.requires_api_key" class="option-hint">无需 Key</span>
              </div>
            </el-option>
          </el-select>
          <p v-if="selectedProviderMeta" class="field-hint">
            {{ selectedProviderMeta.description }}
          </p>
        </el-form-item>

        <el-form-item label="模型名称">
          <el-input v-model="form.model_name" placeholder="例如：gpt-4o / seedance-1.0" />
        </el-form-item>

        <el-form-item label="Base URL">
          <el-input v-model="form.base_url" placeholder="https://api.example.com/v1" />
        </el-form-item>

        <el-form-item label="API Key">
          <el-input
            v-model="form.api_key"
            type="password"
            show-password
            :placeholder="editingId ? '留空表示不修改现有 Key' : 'sk-...（加密存储）'"
          />
          <p class="field-hint">保存后以 Fernet 密文落库，页面仅显示脱敏结果。</p>
        </el-form-item>

        <div class="switch-row">
          <el-switch v-model="form.is_default" active-text="设为该类别默认" />
          <el-switch v-model="form.enabled" active-text="启用" />
        </div>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitForm">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.providers-view {
  min-height: 100vh;
  background:
    radial-gradient(circle at 85% -5%, rgba(124, 92, 255, 0.12), transparent 42%),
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
  border-color: rgba(124, 92, 255, 0.5);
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

.config-card {
  display: flex;
  flex-direction: column;
  gap: var(--sd-space-3);
  padding: var(--sd-space-4);
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-lg);
  transition: all var(--sd-duration-base) var(--sd-ease);
}

.config-card:hover {
  border-color: var(--sd-border-default);
  box-shadow: var(--sd-shadow-sm);
}

.config-card.is-default {
  border-color: rgba(124, 92, 255, 0.45);
  box-shadow: 0 0 0 1px rgba(124, 92, 255, 0.18);
}

.config-card.is-disabled {
  opacity: 0.62;
}

.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}

.card-title {
  font-size: 14px;
  font-weight: 600;
}

.card-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}

.badge {
  padding: 1px 8px;
  font-size: 10px;
  border-radius: var(--sd-radius-full);
  border: 1px solid var(--sd-border-subtle);
}

.provider-badge {
  font-family: var(--sd-font-mono);
  color: var(--sd-accent);
  background-color: var(--sd-accent-soft);
  border-color: rgba(61, 219, 217, 0.28);
}

.default-badge {
  color: var(--sd-primary-hover);
  background-color: var(--sd-primary-soft);
  border-color: rgba(124, 92, 255, 0.36);
}

.disabled-badge {
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
}

.card-meta {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
}

.meta-row {
  display: flex;
  gap: var(--sd-space-3);
  font-size: 12px;
}

.meta-row dt {
  flex-shrink: 0;
  width: 64px;
  color: var(--sd-text-tertiary);
}

.meta-row dd {
  margin: 0;
  overflow: hidden;
  color: var(--sd-text-secondary);
}

.ellipsis {
  text-overflow: ellipsis;
  white-space: nowrap;
}

.key-masked {
  letter-spacing: 0.6px;
}

.key-secure {
  margin-left: 4px;
  font-size: 10px;
}

.key-empty {
  font-family: var(--sd-font-sans);
  font-size: 11px;
  color: var(--sd-text-disabled);
}

.card-actions {
  display: flex;
  gap: var(--sd-space-2);
  justify-content: flex-end;
  padding-top: var(--sd-space-2);
  border-top: 1px solid var(--sd-border-subtle);
}

.option-row {
  display: flex;
  gap: var(--sd-space-3);
  align-items: center;
  justify-content: space-between;
}

.option-hint {
  font-size: 10px;
  color: var(--sd-success);
}

.field-hint {
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--sd-text-tertiary);
}

.switch-row {
  display: flex;
  gap: var(--sd-space-6);
  padding-top: var(--sd-space-2);
}
</style>
