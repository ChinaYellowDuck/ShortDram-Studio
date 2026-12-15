<script setup lang="ts">
/**
 * 模板库弹窗：浏览 / 应用 / 新建项目 / 删除自定义模板。
 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, ref, watch } from 'vue'

import templatesApi from '@/api/templates'
import type { TemplateSummary } from '@/types/template'
import { TEMPLATE_CATEGORY_LABELS } from '@/types/template'

const props = defineProps<{
  modelValue: boolean
  /** 当前画布项目（为空时只能「用模板新建项目」） */
  projectId?: string | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  applied: []
  created: [projectId: string]
}>()

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const templates = ref<TemplateSummary[]>([])
const loading = ref(false)
const applyingId = ref<string | null>(null)
const activeCategory = ref<string>('all')

const categories = computed(() => {
  const set = new Set<string>()
  for (const template of templates.value) set.add(template.category)
  return ['all', ...Array.from(set)]
})

const filtered = computed(() =>
  activeCategory.value === 'all'
    ? templates.value
    : templates.value.filter((template) => template.category === activeCategory.value),
)

async function load() {
  loading.value = true
  try {
    templates.value = await templatesApi.list()
  } catch {
    // 拦截器已提示
  } finally {
    loading.value = false
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) void load()
  },
)

function categoryLabel(category: string): string {
  if (category === 'all') return '全部'
  return TEMPLATE_CATEGORY_LABELS[category] ?? category
}

async function applyToCanvas(template: TemplateSummary) {
  if (!props.projectId) {
    ElMessage.warning('当前没有打开的画布，请改用「新建项目」')
    return
  }
  applyingId.value = template.id
  try {
    const result = await templatesApi.apply(template.id, props.projectId)
    if (result.errors.length > 0) {
      ElMessage.warning(
        `已应用 ${result.node_count} 个节点，${result.errors.length} 项被跳过`,
      )
    } else {
      ElMessage.success(`已应用「${result.template_name}」，共 ${result.node_count} 个节点`)
    }
    emit('applied')
    visible.value = false
  } catch {
    // 拦截器已提示
  } finally {
    applyingId.value = null
  }
}

async function instantiate(template: TemplateSummary) {
  applyingId.value = template.id
  try {
    const result = await templatesApi.instantiate(template.id)
    ElMessage.success(`已创建项目「${result.project_name}」`)
    emit('created', result.project_id)
    visible.value = false
  } catch {
    // 拦截器已提示
  } finally {
    applyingId.value = null
  }
}

async function removeTemplate(template: TemplateSummary) {
  try {
    await ElMessageBox.confirm(`确定删除模板「${template.name}」？`, '删除模板', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await templatesApi.remove(template.id)
    ElMessage.success('模板已删除')
    await load()
  } catch {
    // 拦截器已提示
  }
}
</script>

<template>
  <el-dialog v-model="visible" title="模板库" width="760px" class="template-dialog">
    <div class="category-tabs">
      <button
        v-for="category in categories"
        :key="category"
        class="category-tab"
        :class="{ 'is-active': activeCategory === category }"
        type="button"
        @click="activeCategory = category"
      >
        {{ categoryLabel(category) }}
      </button>
    </div>

    <el-skeleton v-if="loading" :rows="4" animated />

    <el-empty v-else-if="filtered.length === 0" description="暂无模板" />

    <div v-else class="template-grid">
      <article v-for="template in filtered" :key="template.id" class="template-card">
        <header class="card-head">
          <h3 class="card-title">{{ template.name }}</h3>
          <span v-if="template.is_builtin" class="builtin-badge">内置</span>
        </header>

        <p class="card-desc">{{ template.description || '暂无描述' }}</p>

        <div class="card-stats">
          <span class="stat">{{ template.node_count }} 节点</span>
          <span class="stat">{{ template.edge_count }} 连线</span>
          <span class="stat category">{{ categoryLabel(template.category) }}</span>
        </div>

        <footer class="card-actions">
          <el-button
            size="small"
            type="primary"
            :disabled="!projectId"
            :loading="applyingId === template.id"
            @click="applyToCanvas(template)"
          >
            应用到画布
          </el-button>
          <el-button size="small" :loading="applyingId === template.id" @click="instantiate(template)">
            新建项目
          </el-button>
          <el-button
            v-if="!template.is_builtin"
            size="small"
            type="danger"
            plain
            @click="removeTemplate(template)"
          >
            删除
          </el-button>
        </footer>
      </article>
    </div>

    <template #footer>
      <span v-if="!projectId" class="footer-hint">当前未打开画布，仅可「新建项目」</span>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.category-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: var(--sd-space-4);
}

.category-tab {
  padding: 5px 12px;
  font-size: 12px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background-color: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-full);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.category-tab:hover {
  color: var(--sd-text-primary);
  border-color: var(--sd-border-default);
}

.category-tab.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border-md);
}

.template-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--sd-space-3);
  max-height: 60vh;
  overflow-y: auto;
}

.template-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: var(--sd-space-3) var(--sd-space-4);
  background-color: var(--sd-bg-panel);
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-md);
}

.card-head {
  display: flex;
  gap: 8px;
  align-items: center;
  justify-content: space-between;
}

.card-title {
  font-size: 13px;
  font-weight: 600;
}

.builtin-badge {
  padding: 1px 7px;
  font-size: 10px;
  color: var(--sd-accent);
  background-color: var(--sd-accent-soft);
  border: 1px solid var(--sd-accent-border-soft);
  border-radius: var(--sd-radius-full);
}

.card-desc {
  display: -webkit-box;
  overflow: hidden;
  font-size: 11px;
  line-height: 1.6;
  color: var(--sd-text-tertiary);
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.card-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.stat {
  padding: 1px 7px;
  font-size: 10px;
  color: var(--sd-text-tertiary);
  background-color: var(--sd-bg-elevated);
  border-radius: var(--sd-radius-full);
}

.stat.category {
  color: var(--sd-node-script);
  background-color: var(--sd-script-soft);
}

.card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding-top: 6px;
  border-top: 1px solid var(--sd-border-subtle);
}

.footer-hint {
  margin-right: auto;
  font-size: 11px;
  color: var(--sd-text-tertiary);
}
</style>
