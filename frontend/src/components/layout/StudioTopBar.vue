<script setup lang="ts">
/** 顶部导航栏：品牌标识 + 主导航 + 后端连通状态。 */
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { systemApi } from '@/api/system'
import ThemeToggle from '@/components/common/ThemeToggle.vue'

const route = useRoute()
const router = useRouter()

const backendOnline = ref<boolean | null>(null)
const backendVersion = ref('')

const navItems = [
  { name: 'home', label: '项目大厅', path: '/' },
  { name: 'assets', label: '资产库', path: '/assets' },
  { name: 'providers', label: '模型配置', path: '/providers' },
]

function isActive(name: string): boolean {
  if (name === 'home') return route.name === 'home' || route.name === 'canvas'
  return route.name === name
}

function navigate(path: string) {
  if (route.path !== path) void router.push(path)
}

onMounted(async () => {
  try {
    const health = await systemApi.health()
    backendOnline.value = health.status === 'ok'
    backendVersion.value = health.app_version
  } catch {
    backendOnline.value = false
  }
})
</script>

<template>
  <header class="studio-topbar">
    <div class="brand" @click="navigate('/')">
      <span class="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 32 32" width="22" height="22">
          <defs>
            <linearGradient id="brandGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stop-color="var(--sd-primary)" />
              <stop offset="100%" stop-color="var(--sd-accent)" />
            </linearGradient>
          </defs>
          <path
            d="M9 10h9a5 5 0 0 1 0 10H9z"
            fill="none"
            stroke="url(#brandGrad)"
            stroke-width="2.6"
            stroke-linejoin="round"
          />
          <circle cx="23" cy="10" r="2.8" fill="url(#brandGrad)" />
        </svg>
      </span>
      <span class="brand-text">
        ShortDram<span class="brand-accent">Studio</span>
      </span>
      <span class="brand-badge">v1.0</span>
    </div>

    <nav class="nav">
      <button
        v-for="item in navItems"
        :key="item.name"
        class="nav-item"
        :class="{ 'is-active': isActive(item.name) }"
        type="button"
        @click="navigate(item.path)"
      >
        {{ item.label }}
      </button>
    </nav>

    <div class="status">
      <span class="status-dot" :class="backendOnline === false ? 'is-offline' : 'is-online'" />
      <span class="status-text">
        <template v-if="backendOnline === null">检测后端…</template>
        <template v-else-if="backendOnline">
          后端在线 <span class="sd-mono status-version">v{{ backendVersion }}</span>
        </template>
        <template v-else>后端未连接</template>
      </span>
      <ThemeToggle />
    </div>
  </header>
</template>

<style scoped>
.studio-topbar {
  position: sticky;
  top: 0;
  z-index: 100;
  display: flex;
  align-items: center;
  gap: var(--sd-space-6);
  height: var(--sd-topbar-height);
  padding: 0 var(--sd-space-6);
  background-color: var(--sd-surface-topbar);
  border-bottom: 1px solid var(--sd-border-subtle);
  backdrop-filter: blur(12px);
}

.brand {
  display: flex;
  align-items: center;
  gap: var(--sd-space-2);
  cursor: pointer;
  user-select: none;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: var(--sd-radius-sm);
  background: var(--sd-bg-panel-raised);
  border: 1px solid var(--sd-border-default);
}

.brand-text {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.2px;
  color: var(--sd-text-primary);
}

.brand-accent {
  margin-left: 3px;
  background: linear-gradient(120deg, var(--sd-primary), var(--sd-accent));
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
}

.brand-badge {
  padding: 1px 6px;
  font-size: 10px;
  font-weight: 600;
  color: var(--sd-text-tertiary);
  border: 1px solid var(--sd-border-default);
  border-radius: var(--sd-radius-full);
}

.nav {
  display: flex;
  gap: var(--sd-space-1);
}

.nav-item {
  padding: 6px 14px;
  font-size: 13px;
  font-weight: 500;
  color: var(--sd-text-secondary);
  cursor: pointer;
  background: transparent;
  border: none;
  border-radius: var(--sd-radius-sm);
  transition: all var(--sd-duration-fast) var(--sd-ease);
}

.nav-item:hover {
  color: var(--sd-text-primary);
  background-color: var(--sd-bg-hover);
}

.nav-item.is-active {
  color: var(--sd-text-primary);
  background-color: var(--sd-primary-soft);
}

.status {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-left: auto;
  font-size: 12px;
  color: var(--sd-text-tertiary);
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.status-dot.is-online {
  background-color: var(--sd-success);
  box-shadow: 0 0 8px var(--sd-success-glow);
}

.status-dot.is-offline {
  background-color: var(--sd-danger);
  box-shadow: 0 0 8px var(--sd-danger-glow);
}

.status-version {
  color: var(--sd-text-secondary);
}
</style>
