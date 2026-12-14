<script setup lang="ts">
/**
 * 资产上传 / 编辑弹窗（v1.1-1）。
 *
 * 两种模式共用同一套字段：
 * - 新建：支持拖拽或点击选择本地文件，上传时一并写入 visual_anchor；
 * - 编辑：不重新选文件，只改名称 / 类型 / 作用域 / 锚点 / 描述。
 */
import { ElMessage, type UploadRequestOptions } from 'element-plus'
import { computed, ref, watch } from 'vue'

import { useAssetsStore } from '@/stores/assets'
import type { Asset, AssetType } from '@/types/asset'
import { ASSET_TYPES, ASSET_TYPE_LABELS } from '@/types/asset'

const props = defineProps<{
  modelValue: boolean
  /** 编辑目标；null 表示新建上传 */
  asset?: Asset | null
  /** 当前画布项目（决定默认归属与「全局复用」开关） */
  projectId?: string | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: [asset: Asset]
}>()

const store = useAssetsStore()
const submitting = ref(false)

const form = ref({
  name: '',
  assetType: 'character' as AssetType,
  scope: 'project' as 'project' | 'global',
  visualAnchor: '',
  description: '',
})

const pickedFile = ref<File | null>(null)
const uploadProgress = ref(0)

const visible = computed({
  get: () => props.modelValue,
  set: (value: boolean) => emit('update:modelValue', value),
})

const isEdit = computed(() => Boolean(props.asset))
const title = computed(() => (isEdit.value ? '编辑资产' : '上传新资产'))
const canUseProjectScope = computed(() => Boolean(props.projectId))

watch(
  () => props.modelValue,
  (open) => {
    if (!open) return
    uploadProgress.value = 0
    pickedFile.value = null
    if (props.asset) {
      form.value = {
        name: props.asset.name,
        assetType: props.asset.asset_type as AssetType,
        scope: props.asset.project_id === null ? 'global' : 'project',
        visualAnchor: props.asset.visual_anchor ?? '',
        description: props.asset.description ?? '',
      }
    } else {
      form.value = {
        name: '',
        assetType: 'character',
        scope: canUseProjectScope.value ? 'project' : 'global',
        visualAnchor: '',
        description: '',
      }
    }
  },
  { immediate: true },
)

function applyPickedFile(file: File | null) {
  pickedFile.value = file
  if (file && !form.value.name) {
    form.value.name = file.name.replace(/\.[^.]+$/, '')
  }
}

/** el-upload 变更钩子：只记录文件，真正上传在 submit 时统一提交。 */
function onUploadFileChange(uploadFile: { raw?: File }) {
  applyPickedFile(uploadFile.raw ?? null)
}

/** el-upload 需要一个 http-request 实现，这里阻断自动上传。 */
async function onUploadRequest(options: UploadRequestOptions) {
  applyPickedFile(options.file as File)
  return false
}

async function submit() {
  const name = form.value.name.trim()
  if (!name) {
    ElMessage.warning('请填写资产名称')
    return
  }

  submitting.value = true
  try {
    const projectId = form.value.scope === 'global' ? null : props.projectId

    if (isEdit.value && props.asset) {
      const updated = await store.updateAsset(props.asset.id, {
        name,
        asset_type: form.value.assetType,
        project_id: projectId,
        visual_anchor: form.value.visualAnchor || null,
        description: form.value.description || null,
      })
      ElMessage.success('资产已更新')
      emit('saved', updated)
    } else {
      if (!pickedFile.value) {
        ElMessage.warning('请先选择要上传的文件')
        return
      }
      const asset = await store.uploadAsset(pickedFile.value, {
        projectId,
        assetType: form.value.assetType,
        name,
        description: form.value.description || null,
        visualAnchor: form.value.visualAnchor || null,
      })
      if (asset) {
        ElMessage.success('资产已上传')
        emit('saved', asset)
      }
    }
    visible.value = false
  } catch {
    // 拦截器已提示
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <el-dialog v-model="visible" :title="title" width="520px">
    <el-form label-position="top">
      <el-form-item v-if="!isEdit" label="素材文件" required>
        <el-upload
          drag
          :auto-upload="false"
          :show-file-list="true"
          :limit="1"
          :on-change="onUploadFileChange"
          :http-request="onUploadRequest"
          class="uploader"
        >
          <div class="upload-hint">
            将图片 / 音频拖到此处，或<span class="link">点击选择</span>
          </div>
        </el-upload>
        <p v-if="pickedFile" class="field-hint">已选择：{{ pickedFile.name }}</p>
      </el-form-item>

      <el-form-item label="资产名称" required>
        <el-input v-model="form.name" placeholder="例如：女主角·林夏" maxlength="200" />
      </el-form-item>

      <el-form-item label="资产类型">
        <el-select v-model="form.assetType" style="width: 100%">
          <el-option
            v-for="type in ASSET_TYPES"
            :key="type"
            :label="ASSET_TYPE_LABELS[type]"
            :value="type"
          />
        </el-select>
      </el-form-item>

      <el-form-item label="归属范围">
        <el-radio-group v-model="form.scope">
          <el-radio value="project" :disabled="!canUseProjectScope">当前项目</el-radio>
          <el-radio value="global">全局复用</el-radio>
        </el-radio-group>
      </el-form-item>

      <el-form-item label="视觉锚点（跨镜头一致性描述）">
        <el-input
          v-model="form.visualAnchor"
          type="textarea"
          :rows="2"
          placeholder="例如：黑色短发，米色风衣，冷色调，清冷气质"
        />
        <p class="field-hint">
          锚点会自动注入引用该资产的图片 / 视频节点提示词，保证同一角色跨镜头外观一致。
        </p>
      </el-form-item>

      <el-form-item label="描述">
        <el-input v-model="form.description" type="textarea" :rows="2" placeholder="可选" />
      </el-form-item>
    </el-form>

    <template #footer>
      <el-button @click="visible = false">取消</el-button>
      <el-button type="primary" :loading="submitting" @click="submit">
        {{ isEdit ? '保存' : '上传' }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.uploader :deep(.el-upload) {
  width: 100%;
}

.uploader :deep(.el-upload-dragger) {
  padding: 18px 12px;
  background-color: var(--sd-bg-panel-raised);
  border: 1px dashed var(--sd-border-default);
  border-radius: var(--sd-radius-md);
}

.uploader :deep(.el-upload-dragger:hover) {
  border-color: var(--sd-primary);
}

.upload-hint {
  font-size: 12px;
  color: var(--sd-text-tertiary);
}

.link {
  color: var(--sd-primary-hover);
}

.field-hint {
  margin-top: 4px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--sd-text-tertiary);
}
</style>
