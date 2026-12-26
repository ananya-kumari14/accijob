import { useEffect, useState } from 'react'
import { useAuth } from '../hooks/useAuth'

interface DiagnosticsResponse {
  scope: string
  simulator: {
    matchId: string
    running: boolean
    cycleId: number | null
    lastSeq: number
    lastUpdatedAt: string | null
    avgDeliveryIntervalSec: number | null
  }
  realtime: {
    activeConnections: number
    totalReconnections: number
    totalReplayedDeliveries: number
    broadcastFailures: number
    slowClientDisconnections: number
    maxQueueDepthSeen: number
    lastServerDispatchLatencyMs: number
  }
  ai: {
    providerConfigured: boolean
    pendingCommentaryJobs: number
    commentaryGenerated: number
    commentaryFallback: number
    qaRequests: number
    qaUnsupported: number
  }
  chat: {
    submissionAttempts: number
    approvedMessages: number
    blockedMessages: number
    rateLimitedRequests: number
    providerFailures: number
  }
  predictions: {
    accepted: number
    pendingSettlement: number
    settled: number
  }
}

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/$/, '')

export function MatchControlPage() {
  const { user, token } = useAuth()
  const [data, setData] = useState<DiagnosticsResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!token) return
    let active = true
    const load = () => {
      fetch(`${API_BASE_URL}/api/admin/diagnostics`, {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then(async (res) => {
          if (!res.ok) {
            throw new Error(
              res.status === 403 ? 'Admin access required.' : 'Could not load diagnostics.',
            )
          }
          return (await res.json()) as DiagnosticsResponse
        })
        .then((json) => {
          if (active) {
            setData(json)
            setError(null)
          }
        })
        .catch((err: unknown) => {
          if (active) setError(err instanceof Error ? err.message : 'Diagnostics unavailable.')
        })
    }
    load()
    const timer = window.setInterval(load, 4000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [token])

  if (!user || user.role !== 'admin') {
    return (
      <main className="mx-auto max-w-3xl px-4 py-12">
        <div className="rounded-xl border border-[#EF5350]/40 bg-[#EF5350]/10 p-6 text-sm text-[#F1F5F9]">
          Admin access required to view Match Control diagnostics.
        </div>
      </main>
    )
  }

  return (
    <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6 space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-[#B6F34A]">
          Admin · Process-Local Telemetry
        </p>
        <h1 className="mt-1 text-2xl font-bold text-[#F1F5F9]">Match Control</h1>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-[#EF5350]/40 bg-[#EF5350]/10 p-4 text-sm text-[#FCA5A5]">
          {error}
        </div>
      )}

      {data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div className="rounded-xl border border-[#253340] bg-[#141D24] p-5 space-y-2 text-xs">
            <h2 className="font-bold text-[#F1F5F9]">Simulator</h2>
            <p className="font-mono text-[#94A3B8]">Match: <span className="text-[#F1F5F9]">{data.simulator.matchId}</span></p>
            <p className="font-mono text-[#94A3B8]">Running: <span className="text-[#19C987]">{String(data.simulator.running)}</span></p>
            <p className="font-mono text-[#94A3B8]">Cycle / Seq: <span className="text-[#F1F5F9]">C{data.simulator.cycleId} · #{data.simulator.lastSeq}</span></p>
            <p className="font-mono text-[#94A3B8]">Avg interval: <span className="text-[#F1F5F9]">{data.simulator.avgDeliveryIntervalSec ?? '—'}s</span></p>
          </div>

          <div className="rounded-xl border border-[#253340] bg-[#141D24] p-5 space-y-2 text-xs">
            <h2 className="font-bold text-[#F1F5F9]">Realtime (WebSockets)</h2>
            <p className="font-mono text-[#94A3B8]">Active WS: <span className="text-[#F1F5F9]">{data.realtime.activeConnections}</span></p>
            <p className="font-mono text-[#94A3B8]">Replays: <span className="text-[#F1F5F9]">{data.realtime.totalReplayedDeliveries}</span></p>
            <p className="font-mono text-[#94A3B8]">Slow drops: <span className="text-[#F1F5F9]">{data.realtime.slowClientDisconnections}</span></p>
            <p className="font-mono text-[#94A3B8]">Dispatch lat: <span className="text-[#F1F5F9]">{data.realtime.lastServerDispatchLatencyMs} ms</span></p>
          </div>

          <div className="rounded-xl border border-[#253340] bg-[#141D24] p-5 space-y-2 text-xs">
            <h2 className="font-bold text-[#F1F5F9]">AI &amp; Commentary</h2>
            <p className="font-mono text-[#94A3B8]">Gemini key: <span className="text-[#F1F5F9]">{data.ai.providerConfigured ? 'Configured' : 'Unset'}</span></p>
            <p className="font-mono text-[#94A3B8]">Pending jobs: <span className="text-[#F1F5F9]">{data.ai.pendingCommentaryJobs}</span></p>
            <p className="font-mono text-[#94A3B8]">Generated / Fallback: <span className="text-[#F1F5F9]">{data.ai.commentaryGenerated} / {data.ai.commentaryFallback}</span></p>
            <p className="font-mono text-[#94A3B8]">Q&amp;A / Refused: <span className="text-[#F1F5F9]">{data.ai.qaRequests} / {data.ai.qaUnsupported}</span></p>
          </div>

          <div className="rounded-xl border border-[#253340] bg-[#141D24] p-5 space-y-2 text-xs">
            <h2 className="font-bold text-[#F1F5F9]">Chat &amp; Moderation</h2>
            <p className="font-mono text-[#94A3B8]">Attempts: <span className="text-[#F1F5F9]">{data.chat.submissionAttempts}</span></p>
            <p className="font-mono text-[#94A3B8]">Approved / Blocked: <span className="text-[#F1F5F9]">{data.chat.approvedMessages} / {data.chat.blockedMessages}</span></p>
            <p className="font-mono text-[#94A3B8]">Rate-limited: <span className="text-[#F1F5F9]">{data.chat.rateLimitedRequests}</span></p>
            <p className="font-mono text-[#94A3B8]">Provider fails: <span className="text-[#F1F5F9]">{data.chat.providerFailures}</span></p>
          </div>

          <div className="rounded-xl border border-[#253340] bg-[#141D24] p-5 space-y-2 text-xs">
            <h2 className="font-bold text-[#F1F5F9]">Predictions</h2>
            <p className="font-mono text-[#94A3B8]">Accepted: <span className="text-[#F1F5F9]">{data.predictions.accepted}</span></p>
            <p className="font-mono text-[#94A3B8]">Pending settlement: <span className="text-[#F1F5F9]">{data.predictions.pendingSettlement}</span></p>
            <p className="font-mono text-[#94A3B8]">Settled: <span className="text-[#F1F5F9]">{data.predictions.settled}</span></p>
          </div>
        </div>
      )}
    </main>
  )
}
