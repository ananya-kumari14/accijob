import { useEffect, useRef, useState } from 'react'
import { ApiError, matchApi } from '../services/api'
import type { BallEvent, MatchScorecard, MatchSummary } from '../types/match'

const POLL_INTERVAL_MS = 3000
const INITIAL_BALL_WINDOW = 30

export interface MatchPollingState {
  match: MatchSummary | null
  scorecard: MatchScorecard | null
  balls: BallEvent[]
  loading: boolean
  error: string | null
  lastPolledAt: string | null
  transportLabel: string
}

/**
 * Temporary Phase 3 sequential REST polling hook.
 * Guarantees no overlapping requests, uses incremental `?since=` cursors,
 * and cleans up cleanly on unmount. Designed to be replaced by WebSockets in Phase 4.
 */
export function useMatchPolling(matchId = 'demo'): MatchPollingState {
  const [match, setMatch] = useState<MatchSummary | null>(null)
  const [scorecard, setScorecard] = useState<MatchScorecard | null>(null)
  const [balls, setBalls] = useState<BallEvent[]>([])
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)
  const [lastPolledAt, setLastPolledAt] = useState<string | null>(null)

  const lastSeqRef = useRef<number | null>(null)

  useEffect(() => {
    let active = true
    let timeoutId: number | undefined
    let controller = new AbortController()

    const pollOnce = async () => {
      controller = new AbortController()
      try {
        const listRes = await matchApi.listMatches(controller.signal)
        const found = listRes.matches.find((m) => m.id === matchId) ?? null
        if (!found) {
          throw new ApiError(`Match "${matchId}" was not found.`, 404, 'NOT_FOUND')
        }

        // On first visit, fetch a bounded window of recent balls without changing backend semantics.
        const since =
          lastSeqRef.current === null
            ? Math.max(0, found.lastSeq - INITIAL_BALL_WINDOW)
            : lastSeqRef.current

        const [ballsRes, scorecardRes] = await Promise.all([
          matchApi.getBallsSince(matchId, since, controller.signal),
          matchApi.getScorecard(matchId, controller.signal),
        ])

        if (!active) return

        setMatch(found)
        setScorecard(scorecardRes)
        if (ballsRes.balls.length > 0) {
          setBalls((prev) => {
            const seen = new Set(prev.map((b) => b.seq))
            const merged = [...prev]
            for (const b of ballsRes.balls) {
              if (!seen.has(b.seq)) {
                merged.push(b)
                seen.add(b.seq)
              }
            }
            merged.sort((a, b) => a.seq - b.seq)
            // Keep latest 120 balls in memory for smooth mobile rendering.
            return merged.length > 120 ? merged.slice(merged.length - 120) : merged
          })
          lastSeqRef.current = ballsRes.balls[ballsRes.balls.length - 1].seq
        } else if (lastSeqRef.current === null) {
          lastSeqRef.current = found.lastSeq
        }

        setError(null)
        setLastPolledAt(new Date().toISOString())
      } catch (err: unknown) {
        if (!active) return
        if (err instanceof DOMException && err.name === 'AbortError') return
        const message =
          err instanceof ApiError
            ? err.message
            : 'Unable to load match updates. Retrying shortly.'
        setError(message)
      } finally {
        if (active) {
          setLoading(false)
          timeoutId = window.setTimeout(pollOnce, POLL_INTERVAL_MS)
        }
      }
    }

    pollOnce()

    return () => {
      active = false
      controller.abort()
      if (timeoutId !== undefined) {
        window.clearTimeout(timeoutId)
      }
    }
  }, [matchId])

  return {
    match,
    scorecard,
    balls,
    loading,
    error,
    lastPolledAt,
    transportLabel: 'Polling updates (~3s) · WebSockets in Phase 4',
  }
}
