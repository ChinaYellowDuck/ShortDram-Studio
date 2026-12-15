<script setup lang="ts">
/** 单条模型配置卡片。 */
import type { ProviderConfig } from '@/types/provider'

const props = defineProps<{ config: ProviderConfig }>()

const emit = defineEmits<{
  edit: [config: ProviderConfig]
  setDefault: [config: ProviderConfig]
  remove: [config: ProviderConfig]
}>()
</script>

<template>
  <article
    class="config-card"
    :class="{ 'is-default': props.config.is_default, 'is-disabled': !props.config.enabled }"
  >
    <header class="card-head">
      <div>
        <h3 class="card-title">{{ props.config.name }}</h3>
        <div class="card-badges">
          <span class="badge provider-badge">{{ props.config.provider }}</span>
          <span v-if="props.config.is_default" class="badge default-badge">默认</span>
          <span v-if="!props.config.enabled" class="badge disabled-badge">已停用</span>
        </div>
      </div>
    </header>

    <dl class="card-meta">
      <div class="meta-row">
        <dt>模型</dt>
        <dd class="sd-mono">{{ props.config.model_name || '—' }}</dd>
      </div>
      <div class="meta-row">
        <dt>Base URL</dt>
        <dd class="sd-mono ellipsis" :title="props.config.base_url ?? ''">
          {{ props.config.base_url || '默认' }}
        </dd>
      </div>
      <div class="meta-row">
        <dt>API Key</dt>
        <dd class="sd-mono">
          <template v-if="props.config.has_api_key">
            <span class="key-masked">{{ props.config.api_key_masked }}</span>
            <span class="key-secure" title="已加密存储">🔒</span>
          </template>
          <span v-else class="key-empty">未设置（无需 Key）</span>
        </dd>
      </div>
    </dl>

    <footer class="card-actions">
      <el-button size="small" @click="emit('edit', props.config)">编辑</el-button>
      <el-button
        size="small"
        :disabled="props.config.is_default"
        @click="emit('setDefault', props.config)"
      >
        设为默认
      </el-button>
      <el-button size="small" type="danger" plain @click="emit('remove', props.config)">
        删除
      </el-button>
    </footer>
  </article>
</template>

<style scoped>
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
  border-color: var(--sd-primary-border-md);
  box-shadow: 0 0 0 1px var(--sd-primary-ring);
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
  border-color: var(--sd-accent-border-soft);
}

.default-badge {
  color: var(--sd-primary-hover);
  background-color: var(--sd-primary-soft);
  border-color: var(--sd-primary-border-soft);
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
</style>
