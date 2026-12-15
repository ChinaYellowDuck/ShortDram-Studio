<script setup lang="ts">
/**
 * 主题切换按钮（v1.1-3）：图标按钮 + Tooltip，点击在暗 / 亮之间切换。
 *
 * 图标语义：当前为暗色时显示太阳（点击切到亮色），当前为亮色时显示月亮
 * （点击切到暗色），与常见创作工具习惯一致。
 */
import { ElTooltip } from 'element-plus'
import { computed } from 'vue'

import { useThemeStore } from '@/stores/theme'

const props = defineProps<{
  /** 是否显示文字（默认仅图标，适合顶栏） */
  showLabel?: boolean
}>()

const theme = useThemeStore()

const isDark = computed(() => theme.isDark)
const nextLabel = computed(() => (isDark.value ? '切换到亮色模式' : '切换到暗色模式'))
const currentLabel = computed(() => (isDark.value ? '暗色' : '亮色'))

function onToggle() {
  theme.toggle()
}
</script>

<template>
  <el-tooltip :content="nextLabel" placement="bottom" :show-after="260">
    <button
      class="theme-toggle"
      :class="{ 'is-dark': isDark }"
      type="button"
      :aria-label="nextLabel"
      :title="nextLabel"
      @click="onToggle"
    >
      <!-- 当前暗色 -> 显示太阳图标（点击切亮） -->
      <svg
        v-if="isDark"
        class="icon"
        viewBox="0 0 24 24"
        width="15"
        height="15"
        fill="none"
        stroke="currentColor"
        stroke-width="1.9"
        stroke-linecap="round"
      >
        <circle cx="12" cy="12" r="4.1" />
        <path
          d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2M5.2 5.2l1.6 1.6M17.2 17.2l1.6 1.6M18.8 5.2l-1.6 1.6M6.8 17.2l-1.6 1.6"
        />
      </svg>
      <!-- 当前亮色 -> 显示月亮图标（点击切暗） -->
      <svg v-else class="icon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
        <path d="M20.4 14.2a8.2 8.2 0 1 1-9.6-11 6.4 6.4 0 0 0 9.6 11Z" />
      </svg>
      <span v-if="props.showLabel" class="toggle-label">{{ currentLabel }}</span>
    </button>
  </el-tooltip>
</template>

<style scoped>
.theme-toggle {
  display: inline-flex;
  gap: 5px;
  align-items: center;
  justify-content: center;
  height: 30px;
  padding: 0 8px;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: 1px solid var(--sd-border-subtle);
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.theme-toggle:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
  border-color: var(--sd-border-strong);
}

.theme-toggle:active {
  transform: scale(0.96);
}

.icon {
  flex-shrink: 0;
  color: var(--sd-warning);
}

.theme-toggle.is-dark .icon {
  color: var(--sd-warning);
}

.toggle-label {
  font-size: 12px;
}
</style>
