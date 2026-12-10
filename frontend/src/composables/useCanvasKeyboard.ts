/**
 * 画布键盘快捷键：Delete 删除、Ctrl+G 打组、Ctrl+Z/Y 撤销重做、
 * Ctrl+D 复制、Escape 取消选中。
 */
import { onMounted, onScopeDispose } from 'vue'

export interface CanvasKeyboardHandlers {
  onDelete?: () => void
  onGroup?: () => void
  onUndo?: () => void
  onRedo?: () => void
  onDuplicate?: () => void
  onEscape?: () => void
}

/** 判断事件是否来自可输入的控件（避免抢占输入框按键）。 */
function isEditableTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName.toLowerCase()
  if (tag === 'input' || tag === 'textarea' || tag === 'select') return true
  return target.isContentEditable
}

export function useCanvasKeyboard(handlers: CanvasKeyboardHandlers) {
  function onKeydown(event: KeyboardEvent) {
    if (isEditableTarget(event.target)) return

    const mod = event.ctrlKey || event.metaKey

    if (mod && event.key.toLowerCase() === 'z' && !event.shiftKey) {
      event.preventDefault()
      handlers.onUndo?.()
      return
    }
    if (mod && (event.key.toLowerCase() === 'y' || (event.shiftKey && event.key.toLowerCase() === 'z'))) {
      event.preventDefault()
      handlers.onRedo?.()
      return
    }
    if (mod && event.key.toLowerCase() === 'g') {
      event.preventDefault()
      handlers.onGroup?.()
      return
    }
    if (mod && event.key.toLowerCase() === 'd') {
      event.preventDefault()
      handlers.onDuplicate?.()
      return
    }
    if (event.key === 'Delete' || event.key === 'Backspace') {
      event.preventDefault()
      handlers.onDelete?.()
      return
    }
    if (event.key === 'Escape') {
      handlers.onEscape?.()
    }
  }

  onMounted(() => window.addEventListener('keydown', onKeydown))
  onScopeDispose(() => window.removeEventListener('keydown', onKeydown))
}
