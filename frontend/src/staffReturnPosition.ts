export type ReturnPosition = { attribute: string; value: string; index: number; scroll: number }

export function readReturnPosition(root: HTMLElement | null): ReturnPosition | null {
  const button = document.activeElement
  if (!(button instanceof HTMLButtonElement) || !root?.contains(button)) return null
  for (const attribute of ['data-task-link', 'data-chart-link', 'aria-describedby', 'aria-label']) {
    const value = button.getAttribute(attribute)
    if (value) {
      const candidates = Array.from(root.querySelectorAll('button[' + attribute + ']'))
      return { attribute, value, index: candidates.indexOf(button), scroll: window.scrollY }
    }
  }
  return null
}

/** Defer focus until the originating list's data and lazy-loaded controls are visible. */
export function restoreReturnPosition(root: HTMLElement, position: ReturnPosition) {
  function findRow() {
    const buttons = Array.from(root.querySelectorAll<HTMLButtonElement>('button[' + position.attribute + ']'))
      .filter(button => button.getClientRects().length > 0)
    const target = buttons.find(button => button.getAttribute(position.attribute) === position.value)
      ?? buttons[Math.min(position.index, buttons.length - 1)]
    if (!target) return false
    target.focus({ preventScroll: true })
    window.scrollTo(0, position.scroll)
    return true
  }
  const observer = new MutationObserver(() => { if (findRow()) observer.disconnect() })
  if (!findRow()) observer.observe(root, { childList: true, subtree: true, attributes: true })
  return () => observer.disconnect()
}
