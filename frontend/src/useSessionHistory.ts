import { useLayoutEffect, useRef, useState } from 'react'

/** Browser entries carry an opaque session key and position. Route data lives only in this tab's memory. */
export function useSessionHistory<T>(initial: T, confirmLeave: () => boolean) {
  const [route, setRoute] = useState(initial)
  const [session] = useState(() => crypto.randomUUID())
  const home = useRef(initial)
  const entries = useRef([initial])
  const position = useRef(0)
  const confirm = useRef(confirmLeave)

  useLayoutEffect(() => { confirm.current = confirmLeave }, [confirmLeave])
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
        setRoute(home.current)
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
      setRoute(entries.current[state.position])
    }
    window.addEventListener('popstate', pop)
    return () => window.removeEventListener('popstate', pop)
  }, [session])

  function navigate(next: T, replace = false) {
    if (replace) {
      entries.current[position.current] = next
    } else {
      entries.current.splice(position.current + 1, Infinity, next)
      position.current += 1
      window.history.pushState({ emrSession: session, position: position.current }, '')
    }
    setRoute(next)
  }
  return { route, navigate }
}
