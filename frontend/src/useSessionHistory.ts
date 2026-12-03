import { useLayoutEffect, useRef, useState } from 'react'

/** Browser entries carry an opaque session key and position. Route data lives only in this tab's memory. */
export function useSessionHistory<T>(initial: T, confirmLeave: () => boolean, onRestore?: (saved: T) => void) {
  const [route, setRoute] = useState(initial)
  const [session] = useState(() => crypto.randomUUID())
  const home = useRef(initial)
  const entries = useRef([initial])
  const position = useRef(0)
  const confirm = useRef(confirmLeave)
  const restore = useRef(onRestore)

  useLayoutEffect(() => { confirm.current = confirmLeave; restore.current = onRestore }, [confirmLeave, onRestore])
  useLayoutEffect(() => {
    window.history.replaceState({ emrSession: session, position: position.current }, '')
    let restoring = false
    function pop(event: PopStateEvent) {
      const state = event.state
      if (state?.emrSession !== session || !Number.isInteger(state.position) ||
          state.position < 0 || state.position >= entries.current.length) {
        // An older login cannot restore a protected screen into this session.
        position.current = 0
        entries.current = [home.current]
        window.history.replaceState({ emrSession: session, position: 0 }, '')
        if (restore.current) restore.current(home.current)
        else setRoute(home.current)
        return
      }
      if (restoring && state.position === position.current) {
        restoring = false
        return
      }
      if (!confirm.current()) {
        restoring = true
        window.history.go(position.current - state.position)
        return
      }
      position.current = state.position
      const saved = entries.current[state.position]
      if (restore.current) restore.current(saved)
      else setRoute(saved)
    }
    window.addEventListener('popstate', pop)
    return () => window.removeEventListener('popstate', pop)
  }, [session])

  function record(next: T, replace = false) {
    if (replace) {
      entries.current[position.current] = next
    } else {
      entries.current.splice(position.current + 1, Infinity, next)
      position.current += 1
      window.history.pushState({ emrSession: session, position: position.current }, '')
    }
  }

  function navigate(next: T, replace = false) {
    record(next, replace)
    setRoute(next)
  }

  function backTo(matches: (value: T) => boolean) {
    for (let index = position.current - 1; index >= 0; index -= 1) {
      if (matches(entries.current[index])) {
        window.history.go(index - position.current)
        return true
      }
    }
    return false
  }
  return { route, navigate, record, backTo }
}
