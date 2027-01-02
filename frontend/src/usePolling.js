/**
 * usePolling(fn, intervalMs, deps)
 *
 * Calls fn() immediately, then every intervalMs while the tab is visible.
 * Pauses automatically when the browser tab is hidden (visibilitychange),
 * and fires once more immediately when the tab comes back.
 *
 * fn must be a stable reference (wrap with useCallback in the caller).
 */
import { useEffect, useRef } from 'react'

export function usePolling(fn, intervalMs, enabled = true) {
  const fnRef = useRef(fn)
  fnRef.current = fn

  useEffect(() => {
    if (!enabled) return

    let timer = null

    const schedule = () => {
      timer = setInterval(() => {
        if (document.visibilityState !== 'hidden') fnRef.current()
      }, intervalMs)
    }

    const onVisible = () => {
      if (document.visibilityState === 'visible') {
        fnRef.current()        // fire immediately on tab focus
        clearInterval(timer)
        schedule()
      }
    }

    fnRef.current()            // fire on mount
    schedule()
    document.addEventListener('visibilitychange', onVisible)

    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [intervalMs, enabled])   // eslint-disable-line react-hooks/exhaustive-deps
}
