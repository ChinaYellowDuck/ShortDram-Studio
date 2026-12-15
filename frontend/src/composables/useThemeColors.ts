/**
 * 主题相关的运行时颜色工具（v1.1-3）。
 *
 * 用于把「JS 里需要色值」的场景（Vue Flow Background / MiniMap / 节点句柄等）
 * 统一改为读取当前主题的 CSS 变量，避免硬编码暗色导致亮色模式割裂。
 */
import { computed } from 'vue'

import { useThemeStore } from '@/stores/theme'
import type { DataType, NodeStatus, NodeType } from '@/types/canvas'

/** 读取当前生效主题下的 CSS 变量值（含 fallback）。 */
export function cssVar(name: string, fallback = ''): string {
  if (typeof window === 'undefined' || typeof document === 'undefined') return fallback
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value || fallback
}

/**
 * 返回响应主题变化的 CSS 变量颜色（Vue computed）。
 * 主题切换时 `theme.resolved` 变化会触发重新求值。
 */
export function useThemeColor() {
  const theme = useThemeStore()

  function resolve(name: string, fallback: string): string {
    // 依赖 theme.resolved，主题切换后重新计算
    void theme.resolved
    return cssVar(name, fallback)
  }

  return {
    theme,
    resolve,
    /** 当前画布网格线颜色 */
    gridPattern: computed(() => {
      void theme.resolved
      return cssVar('--sd-grid-pattern', 'rgba(255,255,255,0.05)')
    }),
    /** 当前小地图背景 */
    minimapBg: computed(() => {
      void theme.resolved
      return cssVar('--sd-minimap-bg', 'rgba(11,13,18,0.9)')
    }),
    /** 小地图遮罩 */
    minimapMask: computed(() => {
      void theme.resolved
      return theme.isDark ? 'rgba(7, 8, 12, 0.72)' : 'rgba(15, 23, 42, 0.18)'
    }),
    /** 小地图节点底色 */
    minimapNode: computed(() => {
      void theme.resolved
      return cssVar('--sd-bg-elevated', '#1d222e')
    }),
    /** 底部控制栏半透明背景 */
    floatingBarBg: computed(() => {
      void theme.resolved
      return cssVar('--sd-surface-glass', 'rgba(18,21,29,0.94)')
    }),
  }
}

/** 按主题读取节点/端口/状态色（供 NodeShell 等 JS 取色场景）。 */
export function themeTokenColors() {
  const theme = useThemeStore()
  return computed<{
    nodes: Record<NodeType, string>
    ports: Record<DataType, string>
    status: Record<NodeStatus, string>
  }>(() => {
    void theme.resolved
    const read = (name: string, fallback: string) => cssVar(name, fallback)
    const text = read('--sd-node-text', '#60a5fa')
    const image = read('--sd-node-image', '#34d399')
    const video = read('--sd-node-video', '#f472b6')
    const audio = read('--sd-node-audio', '#fbbf24')
    const script = read('--sd-node-script', '#a78bfa')
    const group = read('--sd-node-group', '#64748b')
    return {
      nodes: { text, image, video, audio, script, group },
      ports: { text, image, video, audio, script },
      status: {
        idle: read('--sd-text-tertiary', '#6d7789'),
        running: text,
        success: image,
        error: read('--sd-danger', '#f87171'),
        stale: audio,
      },
    }
  })
}
