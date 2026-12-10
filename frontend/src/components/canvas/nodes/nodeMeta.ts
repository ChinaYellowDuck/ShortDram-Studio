/** 节点尺寸、端口与状态色的共享常量。 */
import type { DataType, NodeStatus, NodeType } from '@/types/canvas'

/** 端口数据类型 -> 颜色（与 tokens.css 的 --sd-node-* 呼应） */
export const DATA_TYPE_COLORS: Record<DataType, string> = {
  text: '#60a5fa',
  image: '#34d399',
  video: '#f472b6',
  audio: '#fbbf24',
  script: '#a78bfa',
}

/** 节点类型 -> 主色 */
export const NODE_TYPE_COLORS: Record<NodeType, string> = {
  text: '#60a5fa',
  image: '#34d399',
  video: '#f472b6',
  audio: '#fbbf24',
  script: '#a78bfa',
  group: '#64748b',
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

/** 运行状态 -> 指示灯颜色与文案 */
export const STATUS_META: Record<NodeStatus, { color: string; label: string }> = {
  idle: { color: '#6d7789', label: '待运行' },
  running: { color: '#60a5fa', label: '运行中' },
  success: { color: '#34d399', label: '已完成' },
  error: { color: '#f87171', label: '失败' },
  stale: { color: '#fbbf24', label: '待重算' },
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
