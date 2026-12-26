import { useEffect, useRef, useState } from 'react'
import { ApiError, matchApi } from '../services/api'
import { loadPocketSnapshot, savePocketSnapshot } from '../services/pocketScorecard'
import type { ChatMessage } from '../types/chat'
import type { BallEvent, MatchScorecard, MatchSummary } from '../types/match'

export type ConnectionStatus =
  | 'live'
  | 'connecting'
  | 'reconnecting'
  | 'catching_up'
  | 'offline'
  | 'unavailable'

const INITIAL_BALL_WINDOW = 30
const BASE_BACKOFF_MS = 500
const MAX_BACKOFF_MS = 15000
const RECOVERY_BANNER_MS = 5000

function getWebSocketUrl(matchId: string, sinceSeq: number): string {
  const apiBase = (
    import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
  ).replace(/\/$/, '')
  const wsBase = apiBase.replace(/^https:\/\//, 'wss://').replace(/^http:\/\//, 'ws://')
  return `${wsBase}/ws?matchId=${encodeURIComponent(matchId)}&since=${Math.max(0, Math.floor(sinceSeq))}`
}

interface WsBallMessage extends BallEvent {
  type: 'ball'
  serverDispatchedAt?: string
}

interface WsReplayCompleteMessage {
  type: 'replay_complete'
  matchId: string
  replayedCount: number
  lastSeq: number
  mode: 'live'
}

interface WsErrorMessage {
  type: 'error'
  code: string
  message: string
}

interface WsChatMessage {
  type: 'chat'
  message: ChatMessage
}

interface WsCommentaryMessage {
  type: 'commentary'
  matchId: string
  cycleId: number
  ballSeq: number
  commentary: string
  source: 'ai' | 'fallback'
}

type WsMessage =
  | WsBallMessage
  | WsReplayCompleteMessage
  | WsErrorMessage
  | WsChatMessage
  | WsCommentaryMessage

export interface MatchRealtimeState {
  match: MatchSummary | null
  scorecard: MatchScorecard | null
  balls: BallEvent[]
  loading: boolean
  error: string | null
  lastUpdatedAt: string | null
  status: ConnectionStatus
  recoveredCount: number | null
  lastAppliedSeq: number
  latestChatMessage: ChatMessage | null
}

/**
 * Reliable native WebSocket hook with:
 * - Gap-free REST snapshot -> WS `?since=<snapshotSeq>` handoff
 * - Contiguous sequence cursor & duplicate ignoring
 * - Automatic gap detection & MongoDB REST recovery
 * - Exponential backoff with jitter (capped at 15s)
 * - React Strict Mode safe cleanup
 */
export function useMatchWebSocket(matchId = 'demo'): MatchRealtimeState {
  const [match, setMatch] = useState<MatchSummary | null>(null)
  const [scorecard, setScorecard] = useState<MatchScorecard | null>(null)
  const [balls, setBalls] = useState<BallEvent[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [lastUpdatedAt, setLastUpdatedAt] = useState<string | null>(null)
  const [status, setStatus] = useState<ConnectionStatus>('connecting')
  const [recoveredCount, setRecoveredCount] = useState<number | null>(null)
  const [lastAppliedSeq, setLastAppliedSeq] = useState<number>(0)
  const [latestChatMessage, setLatestChatMessage] = useState<ChatMessage | null>(null)

  const lastSeqRef = useRef<number>(0)
  const hasConnectedOnceRef = useRef<boolean>(false)
  const gapRecoveryInFlightRef = useRef<boolean>(false)

  useEffect(() => {
    let active = true
    let ws: WebSocket | null = null
    let reconnectTimer: number | undefined
    let recoveryBannerTimer: number | undefined
    let scorecardRefreshTimer: number | undefined
    let attempt = 0
    const abortController = new AbortController()

    lastSeqRef.current = 0
    hasConnectedOnceRef.current = false
    setLoading(true)
    setError(null)
    setRecoveredCount(null)
    setStatus(navigator.onLine ? 'connecting' : 'offline')

    const applyBall = (incoming: BallEvent) => {
      if (incoming.seq <= lastSeqRef.current) {
        return // Deduplicate already-applied delivery.
      }

      lastSeqRef.current = incoming.seq
      setLastAppliedSeq(incoming.seq)
      setLastUpdatedAt(incoming.createdAt ?? new Date().toISOString())

      setBalls((prev) => {
        if (prev.some((b) => b.seq === incoming.seq)) return prev
        const next = [...prev, incoming].sort((a, b) => a.seq - b.seq)
        return next.length > 120 ? next.slice(next.length - 120) : next
      })

      // Apply authoritative scoreboard snapshot attached to the committed ball.
      const sa = incoming.scoreAfter
      if (sa) {
        setMatch((prev) => {
          if (!prev) return prev
          const updated: MatchSummary = {
            ...prev,
            cycleId: sa.cycleId,
            innings: sa.innings,
            battingTeam: sa.battingTeam,
            bowlingTeam: sa.bowlingTeam,
            lastSeq: Math.max(prev.lastSeq, incoming.seq),
            score: {
              runs: sa.runs,
              wickets: sa.wickets,
              overs: sa.overs,
              legalBalls: sa.legalBalls,
              runRate: sa.runRate,
            },
            updatedAt: incoming.createdAt ?? prev.updatedAt,
          }
          if (sa.innings === 2 && sa.target !== null) {
            updated.target = sa.target
          } else {
            delete updated.target
            delete updated.chase
          }
          return updated
        })
      }
    }

    const refreshSnapshot = async () => {
      try {
        const [listRes, scRes] = await Promise.all([
          matchApi.listMatches(abortController.signal),
          matchApi.getScorecard(matchId, abortController.signal),
        ])
        if (!active) return
        const found = listRes.matches.find((m) => m.id === matchId) ?? null
        if (found) setMatch(found)
        setScorecard(scRes)
      } catch {
        // Keep last good snapshot on transient refresh failure.
      }
    }

    const recoverGap = async (fromSeq: number) => {
      if (gapRecoveryInFlightRef.current || !active) return
      gapRecoveryInFlightRef.current = true
      setStatus('catching_up')
      try {
        const res = await matchApi.getBallsSince(matchId, fromSeq, abortController.signal)
        if (!active) return
        for (const ball of res.balls) {
          applyBall(ball)
        }
        if (res.balls.length > 0) {
          setRecoveredCount(res.balls.length)
          window.clearTimeout(recoveryBannerTimer)
          recoveryBannerTimer = window.setTimeout(() => {
            if (active) setRecoveredCount(null)
          }, RECOVERY_BANNER_MS)
        }
        setStatus('live')
      } catch {
        if (active) setStatus('reconnecting')
      } finally {
        gapRecoveryInFlightRef.current = false
      }
    }

    const scheduleReconnect = () => {
      if (!active) return
      if (!navigator.onLine) {
        setStatus('offline')
        return
      }
      const exp = Math.min(MAX_BACKOFF_MS, BASE_BACKOFF_MS * 2 ** attempt)
      const jitter = Math.floor(Math.random() * Math.min(1000, exp * 0.35))
      const delay = Math.min(MAX_BACKOFF_MS, exp + jitter)
      attempt += 1
      setStatus(hasConnectedOnceRef.current ? 'reconnecting' : 'connecting')
      window.clearTimeout(reconnectTimer)
      reconnectTimer = window.setTimeout(connectWs, delay)
    }

    const connectWs = () => {
      if (!active) return
      if (!navigator.onLine) {
        setStatus('offline')
        return
      }

      const since = lastSeqRef.current
      setStatus(hasConnectedOnceRef.current ? 'catching_up' : 'connecting')

      const socket = new WebSocket(getWebSocketUrl(matchId, since))
      ws = socket

      socket.onopen = () => {
        if (!active) {
          socket.close()
          return
        }
        attempt = 0
        setError(null)
      }

      socket.onmessage = (event: MessageEvent<string>) => {
        if (!active) return
        let msg: WsMessage
        try {
          msg = JSON.parse(event.data) as WsMessage
        } catch {
          return
        }

        if (msg.type === 'ball') {
          if (typeof msg.seq !== 'number' || !Number.isInteger(msg.seq)) return
          if (msg.seq <= lastSeqRef.current) return
          if (lastSeqRef.current > 0 && msg.seq > lastSeqRef.current + 1) {
            // Sequence gap detected -> recover missing committed deliveries from MongoDB.
            void recoverGap(lastSeqRef.current)
            return
          }
          applyBall(msg)

          // Periodically refresh full batter/bowler scorecard details smoothly.
          window.clearTimeout(scorecardRefreshTimer)
          scorecardRefreshTimer = window.setTimeout(() => {
            if (active) void refreshSnapshot()
          }, 250)
          return
        }

        if (msg.type === 'replay_complete') {
          // Non-ball control event never advances ball sequence cursor.
          hasConnectedOnceRef.current = true
          setStatus('live')
          if (msg.replayedCount > 0) {
            setRecoveredCount(msg.replayedCount)
            window.clearTimeout(recoveryBannerTimer)
            recoveryBannerTimer = window.setTimeout(() => {
              if (active) setRecoveredCount(null)
            }, RECOVERY_BANNER_MS)
            void refreshSnapshot()
          }
          return
        }

        if (msg.type === 'commentary') {
          // Non-ball update patches original delivery in-place without advancing ball seq cursor.
          setBalls((prev) =>
            prev.map((b) =>
              b.seq === msg.ballSeq && b.cycleId === msg.cycleId
                ? {
                    ...b,
                    commentary: msg.commentary,
                    commentaryStatus: msg.source === 'ai' ? 'generated' : 'fallback',
                  }
                : b,
            ),
          )
          return
        }

        if (msg.type === 'chat') {
          // Non-ball event never advances the ball sequence cursor.
          setLatestChatMessage(msg.message)
          return
        }

        if (msg.type === 'error') {
          setError(msg.message)
          if (msg.code === 'MATCH_NOT_FOUND') {
            setStatus('unavailable')
          }
        }
      }

      socket.onerror = () => {
        if (!active) return
        if (!navigator.onLine) {
          setStatus('offline')
        }
      }

      socket.onclose = (event) => {
        if (!active) return
        if (event.code === 1008) {
          setStatus('unavailable')
          return
        }
        scheduleReconnect()
      }
    }

    const bootstrap = async () => {
      try {
        const listRes = await matchApi.listMatches(abortController.signal)
        const found = listRes.matches.find((m) => m.id === matchId) ?? null
        if (!found) {
          throw new ApiError(`Match "${matchId}" was not found.`, 404, 'NOT_FOUND')
        }

        const initialSince = Math.max(0, found.lastSeq - INITIAL_BALL_WINDOW)
        const [ballsRes, scorecardRes] = await Promise.all([
          matchApi.getBallsSince(matchId, initialSince, abortController.signal),
          matchApi.getScorecard(matchId, abortController.signal),
        ])
        if (!active) return

        setMatch(found)
        setScorecard(scorecardRes)
        setBalls(ballsRes.balls)
        lastSeqRef.current = found.lastSeq
        setLastAppliedSeq(found.lastSeq)
        setLastUpdatedAt(found.updatedAt ?? new Date().toISOString())
        setLoading(false)
        setError(null)

        // Start WebSocket strictly from the consistent REST snapshot sequence!
        void savePocketSnapshot({
          match: found,
          scorecard: scorecardRes,
          balls: ballsRes.balls,
          lastAppliedSeq: found.lastSeq,
        })
        connectWs()
      } catch (err: unknown) {
        if (!active) return
        if (err instanceof DOMException && err.name === 'AbortError') return
        // Attempt offline Pocket Scorecard recovery from IndexedDB.
        const cached = await loadPocketSnapshot(matchId)
        if (!active) return
        if (cached) {
          setMatch(cached.match)
          setScorecard(cached.scorecard)
          setBalls(cached.recentBalls)
          lastSeqRef.current = cached.lastAppliedSeq
          setLastAppliedSeq(cached.lastAppliedSeq)
          setLastUpdatedAt(cached.savedAt)
          setStatus(navigator.onLine ? 'unavailable' : 'offline')
          setError('Showing Pocket Scorecard snapshot saved offline. Live updates paused.')
          setLoading(false)
          return
        }
        const message =
          err instanceof ApiError
            ? err.message
            : 'Unable to load match data. Retrying shortly.'
        setError(message)
        setStatus(navigator.onLine ? 'unavailable' : 'offline')
        setLoading(false)
      }
    }

    const handleOnline = () => {
      if (!active) return
      attempt = 0
      if (!ws || ws.readyState === WebSocket.CLOSED) {
        connectWs()
      }
    }

    const handleOffline = () => {
      if (!active) return
      setStatus('offline')
    }

    window.addEventListener('online', handleOnline)
    window.addEventListener('offline', handleOffline)

    void bootstrap()

    return () => {
      active = false
      abortController.abort()
      window.removeEventListener('online', handleOnline)
      window.removeEventListener('offline', handleOffline)
      window.clearTimeout(reconnectTimer)
      window.clearTimeout(recoveryBannerTimer)
      window.clearTimeout(scorecardRefreshTimer)
      if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
        ws.close()
      }
    }
  }, [matchId])

  return {
    match,
    scorecard,
    balls,
    loading,
    error,
    lastUpdatedAt,
    status,
    recoveredCount,
    lastAppliedSeq,
    latestChatMessage,
  }
}
