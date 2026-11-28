import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { API_BASE, tokenStore } from '@/api/client'
import { keys } from '@/api/queries'
import type { LiveHello, LiveMessage, LiveStatus, LiveTick } from '@/api/types'

// This module is loaded lazily with the live screen, so it must not live under src/api/: in
// development the mock API's `*/api/*` session guard would answer the module request itself.

/** Waits before reconnecting the push channel: 1, 2, 4, 8 s, then every 15 s. */
export const LIVE_RETRY_MS = [1000, 2000, 4000, 8000, 15_000]
// The server's "do not come back" close codes: no valid session, no such experiment.
const FINAL_CLOSE_CODES = [4401, 4404]

export const liveUrl = (id: string) => `${API_BASE.replace(/^http/, 'ws')}/ws/experiments/${id}`

export interface LiveFeed {
  /** The push channel is open. False: the screen is as current as the 2 s polling. */
  connected: boolean
  status: LiveStatus | null
  tick: LiveTick | null
}

const IDLE: LiveFeed = { connected: false, status: null, tick: null }

/**
 * The live screen's push channel (WebSocket /ws/experiments/:id) while `enabled`.
 *
 * A dropped connection is reopened with backoff and resumes after the last `seq` it saw, so
 * nothing in between is lost. A settled day refetches the timeline at once instead of at the
 * next poll. Polling keeps working without the socket, so a failure here only costs latency.
 */
export function useLiveFeed(id: string, enabled: boolean): LiveFeed {
  const qc = useQueryClient()
  const [feed, setFeed] = useState({ id, ...IDLE })

  useEffect(() => {
    if (!enabled) return
    let socket: WebSocket | undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    let attempt = 0
    let seq: number | undefined
    let done = false

    const open = () => {
      const token = tokenStore.get()
      if (!token) return
      const ws = new WebSocket(liveUrl(id))
      socket = ws
      ws.addEventListener('open', () => {
        ws.send(JSON.stringify({ token, after: seq } satisfies LiveHello))
        setFeed((f) => ({ ...(f.id === id ? f : { id, ...IDLE }), connected: true }))
      })
      ws.addEventListener('message', (event) => {
        const message = JSON.parse(String(event.data)) as LiveMessage
        seq = message.seq
        attempt = 0
        if (message.type === 'day')
          return void qc.invalidateQueries({ queryKey: keys.timeline(id) })
        setFeed((f) => {
          const base = f.id === id ? f : { id, ...IDLE, connected: true }
          return message.type === 'tick'
            ? { ...base, tick: message }
            : { ...base, status: { stream: message.stream, llmDown: message.llmDown } }
        })
      })
      ws.addEventListener('close', (event) => {
        if (done) return
        setFeed((f) => (f.id === id ? { ...f, connected: false } : f))
        if (FINAL_CLOSE_CODES.includes(event.code)) return
        timer = setTimeout(open, LIVE_RETRY_MS[Math.min(attempt, LIVE_RETRY_MS.length - 1)])
        attempt += 1
      })
    }

    open()
    return () => {
      done = true
      clearTimeout(timer)
      socket?.close()
      setFeed((f) => (f.id === id ? { ...f, connected: false } : f))
    }
  }, [id, enabled, qc])

  return enabled && feed.id === id ? feed : IDLE
}
