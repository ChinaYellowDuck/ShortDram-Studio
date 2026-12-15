/**
 * 全局主题状态（v1.1-3）。
 *
 * - 模式：`dark`（默认）/ `light` / `system`（跟随系统 prefers-color-scheme）
 * - 持久化：localStorage('sd-theme') 保存用户选择（dark/light/system）
 * - 生效时同步写入：document.documentElement 的 class="dark"、data-theme
 *   以及 <meta name="theme-color">（移动端浏览器地址栏配色）
 *
 * 注意：首屏防闪烁的「内联初始化脚本」在 `index.html`，它与本文件使用
 * 同一套 key 与判定规则，两端必须保持一致。
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

export type ThemeMode = 'dark' | 'light' | 'system'
export type ResolvedTheme = 'dark' | 'light'

/** localStorage key（index.html 内联脚本同样读取该 key） */
export const THEME_STORAGE_KEY = 'sd-theme'

const DARK_THEME_COLOR = '#0b0d12'
const LIGHT_THEME_COLOR = '#f4f6fa'

const MEDIA_QUERY = '(prefers-color-scheme: light)'

/** 把字符串收敛为合法模式；非法值回落 dark（默认主题）。 */
export function normalizeThemeMode(value: string | null | undefined): ThemeMode {
  return value === 'light' || value === 'system' ? value : 'dark'
}

/** 判断当前系统是否偏好亮色。 */
export function systemPrefersLight(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  return window.matchMedia(MEDIA_QUERY).matches
}

/** 把模式解析为实际生效主题。 */
export function resolveTheme(mode: ThemeMode): ResolvedTheme {
  if (mode === 'system') return systemPrefersLight() ? 'light' : 'dark'
  return mode
}

/** 把主题同步到 DOM：html class / data-theme / meta theme-color。 */
export function applyThemeToDom(resolved: ResolvedTheme): void {
  if (typeof document === 'undefined') return
  const root = document.documentElement
  // Element Plus 暗色变量挂载在 html.dark；这里同时维护 class 与 data-theme
  if (resolved === 'dark') {
    root.classList.add('dark')
  } else {
    root.classList.remove('dark')
  }
  root.setAttribute('data-theme', resolved)

  // theme-color：桌面端无副作用，移动端浏览器地址栏跟随主题
  let meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')
  if (!meta) {
    meta = document.createElement('meta')
    meta.name = 'theme-color'
    document.head.appendChild(meta)
  }
  meta.content = resolved === 'dark' ? DARK_THEME_COLOR : LIGHT_THEME_COLOR
}

function readStoredMode(): ThemeMode {
  if (typeof localStorage === 'undefined') return 'dark'
  try {
    return normalizeThemeMode(localStorage.getItem(THEME_STORAGE_KEY))
  } catch {
    return 'dark'
  }
}

function writeStoredMode(mode: ThemeMode): void {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, mode)
  } catch {
    // 隐私模式等场景下 localStorage 不可写，忽略即可
  }
}

export const useThemeStore = defineStore('theme', () => {
  const mode = ref<ThemeMode>(readStoredMode())
  const systemLight = ref<boolean>(systemPrefersLight())
  const initialized = ref(false)

  const resolved = computed<ResolvedTheme>(() =>
    mode.value === 'system' ? (systemLight.value ? 'light' : 'dark') : mode.value,
  )
  const isDark = computed(() => resolved.value === 'dark')
  const isLight = computed(() => resolved.value === 'light')

  /** 把当前解析结果同步到 DOM（模式变化后调用）。 */
  function syncDom(): void {
    applyThemeToDom(resolved.value)
  }

  /** 切换模式并持久化。 */
  function setMode(next: ThemeMode): void {
    const normalized = normalizeThemeMode(next)
    mode.value = normalized
    writeStoredMode(normalized)
    syncDom()
  }

  /** 在 dark / light 间切换（system 模式下按当前解析结果反向切换）。 */
  function toggle(): void {
    setMode(resolved.value === 'dark' ? 'light' : 'dark')
  }

  /**
   * 初始化：挂载系统主题监听、首次同步 DOM。
   * 可重复调用（幂等），适合在 App 根组件 onMounted 时调用一次。
   */
  function init(): void {
    if (initialized.value) return
    initialized.value = true
    syncDom()

    if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
      const media = window.matchMedia(MEDIA_QUERY)
      const listener = (event: MediaQueryListEvent | MediaQueryList) => {
        systemLight.value = 'matches' in event ? event.matches : Boolean(event)
        if (mode.value === 'system') syncDom()
      }
      // 兼容旧版 Safari 的 addListener
      if (typeof media.addEventListener === 'function') {
        media.addEventListener('change', listener)
      } else if (typeof media.addListener === 'function') {
        media.addListener(listener)
      }
    }
  }

  return {
    mode,
    resolved,
    isDark,
    isLight,
    initialized,
    setMode,
    toggle,
    init,
  }
})
