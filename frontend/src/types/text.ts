/** 文本节点 action 模式与结构化提示词条目类型（v1.1-2）。 */

export type TextAction =
  | 'passthrough'
  | 'novel_to_script'
  | 'extract_characters'
  | 'extract_assets'
  | 'expand'
  | 'rewrite'
  | 'translate'

export const TEXT_ACTION_LABELS: Record<string, string> = {
  passthrough: '原文',
  novel_to_script: '小说转剧本',
  extract_characters: '人物提示词',
  extract_assets: '资产提示词',
  expand: '扩写',
  rewrite: '改写',
  translate: '翻译',
}

/** 下拉选择用的 action 选项（按工作流顺序排列） */
export const TEXT_ACTION_OPTIONS: { value: TextAction; label: string; hint: string }[] = [
  { value: 'passthrough', label: '原文（直出不调模型）', hint: '把文本直接传给下游' },
  { value: 'novel_to_script', label: '小说转剧本', hint: '小说原文改编为短剧剧本' },
  { value: 'extract_characters', label: '人物提示词', hint: '提炼人物定妆提示词' },
  { value: 'extract_assets', label: '资产提示词', hint: '提炼场景/道具提示词' },
  { value: 'expand', label: '扩写', hint: 'LLM 扩写润色' },
  { value: 'rewrite', label: '改写', hint: '保持含义精炼改写' },
  { value: 'translate', label: '翻译', hint: '翻译为英文' },
]

export interface ExtractedPromptItem {
  name: string
  asset_type: string
  description?: string
  visual_anchor?: string
  prompt?: string
  tags?: string[]
}

/** 超过该字数给出分章建议 */
export const NOVEL_LENGTH_HINT = 8000
