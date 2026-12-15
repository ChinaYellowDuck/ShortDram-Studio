/** 节点尺寸、端口与状态色的共享常量。 */
import type { DataType, NodeStatus, NodeType } from '@/types/canvas'

/** 端口数据类型 -> 颜色（引用 CSS 变量，随暗/亮主题自动切换） */
export const DATA_TYPE_COLORS: Record<DataType, string> = {
  text: 'var(--sd-node-text)',
  image: 'var(--sd-node-image)',
  video: 'var(--sd-node-video)',
  audio: 'var(--sd-node-audio)',
  script: 'var(--sd-node-script)',
}

/** 节点类型 -> 主色（CSS 变量） */
export const NODE_TYPE_COLORS: Record<NodeType, string> = {
  text: 'var(--sd-node-text)',
  image: 'var(--sd-node-image)',
  video: 'var(--sd-node-video)',
  audio: 'var(--sd-node-audio)',
  script: 'var(--sd-node-script)',
  group: 'var(--sd-node-group)',
}

/** 节点类型 -> 图标字符 */
export const NODE_TYPE_ICONS: Record<NodeType, string> = {
  text: 'T',
  image: '▣',
  video: '▶',
  audio: '♪',
  script: '☰',
  group: '⊞',
}

/** 运行状态 -> 指示灯颜色（CSS 变量）与文案 */
export const STATUS_META: Record<NodeStatus, { color: string; label: string }> = {
  idle: { color: 'var(--sd-text-tertiary)', label: '待运行' },
  running: { color: 'var(--sd-node-text)', label: '运行中' },
  success: { color: 'var(--sd-success)', label: '已完成' },
  error: { color: 'var(--sd-danger)', label: '失败' },
  stale: { color: 'var(--sd-warning)', label: '待重算' },
}

/** 默认节点尺寸（px），与后端 DEFAULT_NODE_SIZE 对齐。 */
export const NODE_SIZES: Record<NodeType, { width: number; height: number }> = {
  text: { width: 280, height: 200 },
  image: { width: 300, height: 320 },
  video: { width: 320, height: 360 },
  audio: { width: 280, height: 180 },
  script: { width: 340, height: 300 },
  group: { width: 480, height: 360 },
}
