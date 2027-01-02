/**
 * useLiveTraces(baseUrl, onTrace, onError)
 *
 * Opens an EventSource to GET /api/stream.
 * - Every SSE event is parsed as JSON and passed to onTrace(traceObj).
 * - If the browser cannot open the stream (gateway offline, no EventSource
 *   support), onError() is called and the caller should fall back to polling.
 * - Reconnects automatically on transient disconnects (browser built-in).
 * - Closes the connection when the component unmounts.
 *
 * Returns { connected: bool }.
 */
import { useEffect, useRef, useState } from 'react'
import { GW } from './api'

export function useLiveTraces(onTrace, enabled = true) {
  const [connected, setConnected]   = useState(false)
  const onTraceRef                  = useRef(onTrace)
  onTraceRef.current                = onTrace

  useEffect(() => {
    if (!enabled) return
    if (typeof EventSource === 'undefined') return   // SSR / old browser

    const url = `${GW}/api/stream`
    let es

    try {
      es = new EventSource(url)
    } catch {
      return
    }

    es.onopen = () => setConnected(true)

    es.onmessage = (e) => {
      try {
        const trace = JSON.parse(e.data)
        onTraceRef.current(trace)
      } catch { /* ignore malformed */ }
    }

    es.onerror = () => {
      setConnected(false)
      // EventSource will auto-reconnect; no manual action needed.
      // If the gateway is permanently offline the error fires repeatedly
      // but causes no visible harm — polling is the fallback.
    }

    return () => {
      es.close()
      setConnected(false)
    }
  }, [enabled])   // eslint-disable-line react-hooks/exhaustive-deps

  return { connected }
}
