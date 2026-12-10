<script setup lang="ts">
/** 模型配置的「新建/编辑」弹窗表单。 */
import { ElMessage } from 'element-plus'
import { computed, reactive, ref, watch } from 'vue'

import { useProvidersStore } from '@/stores/providers'
import {
  CATEGORY_LABELS,
  type ProviderCategory,
  type ProviderConfig,
} from '@/types/provider'

const props = defineProps<{
  modelValue: boolean
  category: ProviderCategory
  /** 传入表示编辑，null 表示新建 */
  editing: ProviderConfig | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: []
}>()

const store = useProvidersStore()
const submitting = ref(false)

const form = reactive({
  name: '',
  provider: 'mock',
  model_name: '',
  base_url: '',
  api_key: '',
  is_default: false,
  enabled: true,
})

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const availableProviders = computed(() =>
  store.catalog.filter((item) => item.categories.includes(props.category)),
)
const selectedProviderMeta = computed(() =>
  store.catalog.find((item) => item.provider === form.provider),
)

function resetForCreate() {
  const first = availableProviders.value[0]
  form.name = ''
  form.provider = first?.provider ?? 'mock'
  form.model_name = ''
  form.base_url = first?.default_base_url ?? ''
  form.api_key = ''
  form.is_default = false
  form.enabled = true
}

function fillFromConfig(config: ProviderConfig) {
  form.name = config.name
  form.provider = config.provider
  form.model_name = config.model_name ?? ''
  form.base_url = config.base_url ?? ''
  form.api_key = ''
  form.is_default = config.is_default
  form.enabled = config.enabled
}

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    if (props.editing) {
      fillFromConfig(props.editing)
    } else {
      resetForCreate()
    }
  },
  { immediate: true },
)

function onProviderChange(provider: string) {
  const meta = store.catalogFor(provider)
  if (meta?.default_base_url) form.base_url = meta.default_base_url
}

async function submit() {
  if (!form.name.trim()) {
    ElMessage.warning('请填写配置名称')
    return
  }
  submitting.value = true
  try {
    if (props.editing) {
      await store.updateConfig(props.editing.id, {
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
        category: props.category,
        provider: form.provider,
        model_name: form.model_name || null,
        base_url: form.base_url || null,
        api_key: form.api_key || null,
        is_default: form.is_default,
        enabled: form.enabled,
      })
      ElMessage.success('配置已创建')
    }
    visible.value = false
    emit('saved')
  } catch {
    // 拦截器已提示
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <el-dialog
    v-model="visible"
    :title="props.editing ? '编辑模型配置' : `新建${CATEGORY_LABELS[props.category]}`"
    width="520px"
  >
    <el-form label-position="top" @submit.prevent="submit">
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
          :placeholder="props.editing ? '留空表示不修改现有 Key' : 'sk-...（加密存储）'"
        />
        <p class="field-hint">保存后以 Fernet 密文落库，页面仅显示脱敏结果。</p>
      </el-form-item>

      <div class="switch-row">
        <el-switch v-model="form.is_default" active-text="设为该类别默认" />
        <el-switch v-model="form.enabled" active-text="启用" />
      </div>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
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
