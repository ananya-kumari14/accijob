import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { ApiError, predictionApi } from '../../services/api'
import type {
  LeaderboardEntry,
  MyPredictionsResponse,
  PredictionBucket,
  PredictionRecord,
  PredictionWindowStatus,
} from '../../types/prediction'

const BUCKETS: { value: PredictionBucket; label: string; hint: string }[] = [
  { value: '0-5', label: '0–5', hint: 'Quiet over' },
  { value: '6-10', label: '6–10', hint: 'Steady over' },
  { value: '11+', label: '11+', hint: 'Big over' },
]

function resultBadge(pred: PredictionRecord): { text: string; className: string } {
  if (pred.status === 'pending') {
    return {
      text: 'Pending',
      className: 'border-sky-400/40 bg-sky-500/10 text-sky-300',
    }
  }
  if (pred.status === 'void') {
    return {
      text: 'Void',
      className: 'border-[#24324B] bg-[#0B111E] text-[#94A3B8]',
    }
  }
  if (pred.points === 10) {
    return {
      text: '+10 Exact',
      className: 'border-[#B6F34A]/60 bg-[#B6F34A]/15 text-[#B6F34A]',
    }
  }
  if (pred.points === 3) {
    return {
      text: '+3 Near',
      className: 'border-amber-400/50 bg-amber-500/15 text-amber-300',
    }
  }
  return {
    text: '0 pts',
    className: 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#FCA5A5]',
  }
}

interface PredictionArenaProps {
  matchId: string
  refreshToken: number
  onStandingUpdate?: (standing: LeaderboardEntry | null) => void
}

export function PredictionArena({
  matchId,
  refreshToken,
  onStandingUpdate,
}: PredictionArenaProps) {
  const { user, token } = useAuth()
  const [windowStatus, setWindowStatus] = useState<PredictionWindowStatus | null>(null)
  const [mine, setMine] = useState<MyPredictionsResponse | null>(null)
  const [selectedBucket, setSelectedBucket] = useState<PredictionBucket | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)

  const loadData = useCallback(async () => {
    try {
      const status = await predictionApi.getStatus(matchId)
      setWindowStatus(status)
      if (token) {
        const myData = await predictionApi.getMine(matchId, token)
        setMine(myData)
        onStandingUpdate?.(myData.myStanding)
      } else {
        setMine(null)
        onStandingUpdate?.(null)
      }
    } catch {
      // Keep last known state on transient refresh failure.
    }
  }, [matchId, token, onStandingUpdate])

  useEffect(() => {
    void loadData()
  }, [loadData, refreshToken])

  const activePick =
    windowStatus && mine
      ? mine.predictions.find(
          (p) =>
            p.cycleId === windowStatus.cycleId &&
            p.innings === windowStatus.innings &&
            p.over === windowStatus.targetOver,
        ) ?? null
      : null

  const handleSubmit = async () => {
    if (!windowStatus || !selectedBucket || !token || submitting) return
    setSubmitting(true)
    setFeedback(null)
    try {
      await predictionApi.submit(
        matchId,
        {
          innings: windowStatus.innings,
          over: windowStatus.targetOver,
          bucket: selectedBucket,
        },
        token,
      )
      setFeedback({
        kind: 'ok',
        text: `Prediction locked in: ${selectedBucket} runs for Over ${windowStatus.overNumberDisplay}.`,
      })
      setSelectedBucket(null)
      await loadData()
    } catch (err: unknown) {
      const message =
        err instanceof ApiError
          ? err.message
          : 'Could not submit prediction. Please try again.'
      setFeedback({ kind: 'error', text: message })
      await loadData()
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section
      aria-label="Prediction Arena"
      className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 sm:p-7 space-y-5"
    >
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-[#F1F5F9]">Prediction Arena</h2>
          <p className="text-xs text-[#94A3B8]">
            10 pts exact · 3 pts adjacent · locks on first delivery (incl. wide/no-ball)
          </p>
        </div>
        {mine && (
          <div className="rounded-lg border border-[#24324B] bg-[#0B111E] px-2.5 py-1 text-[11px] font-mono text-[#F1F5F9]">
            Streak: <strong className="text-[#B6F34A]">{mine.streak}</strong>
          </div>
        )}
      </div>

      {/* Window status */}
      {windowStatus && (
        <div className="rounded-lg border border-[#24324B] bg-[#0B111E] p-3.5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-[#F1F5F9]">
              Cycle {windowStatus.cycleId} · Inn {windowStatus.innings} · Over{' '}
              {windowStatus.overNumberDisplay}
            </span>
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
                windowStatus.status === 'open'
                  ? 'bg-[#B6F34A]/15 text-[#B6F34A]'
                  : 'bg-[#1C2940] text-[#94A3B8]'
              }`}
            >
              {windowStatus.status === 'open' ? 'Open' : 'Locked'}
            </span>
          </div>

          {!user ? (
            <p className="text-xs text-[#94A3B8]">
              <Link to="/login" className="font-semibold text-[#B6F34A] hover:underline">
                Sign in
              </Link>{' '}
              to predict total runs for this over.
            </p>
          ) : activePick ? (
            <div className="rounded-lg border border-[#B6F34A]/30 bg-[#B6F34A]/10 px-3 py-2 text-xs text-[#F1F5F9]">
              Your pick for Over {windowStatus.overNumberDisplay}:{' '}
              <strong className="font-mono text-[#B6F34A]">{activePick.bucket} runs</strong> (
              {activePick.status})
            </div>
          ) : windowStatus.status !== 'open' ? (
            <p className="text-xs text-[#94A3B8]">
              Window locked because the first delivery of Over {windowStatus.overNumberDisplay} has
              started. Next over opens automatically after 6 legal balls.
            </p>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Run buckets">
                {BUCKETS.map((b) => {
                  const active = selectedBucket === b.value
                  return (
                    <button
                      key={b.value}
                      type="button"
                      role="radio"
                      aria-checked={active}
                      disabled={submitting}
                      onClick={() => setSelectedBucket(b.value)}
                      className={`rounded-lg border px-2 py-2.5 text-center transition cursor-pointer ${
                        active
                          ? 'border-[#B6F34A] bg-[#B6F34A]/15 text-[#B6F34A]'
                          : 'border-[#24324B] bg-[#151F30] text-[#F1F5F9] hover:border-[#B6F34A]/50'
                      }`}
                    >
                      <span className="block font-mono text-sm font-bold">{b.label}</span>
                      <span className="block text-[10px] text-[#94A3B8]">{b.hint}</span>
                    </button>
                  )
                })}
              </div>
              <button
                type="button"
                disabled={!selectedBucket || submitting}
                onClick={handleSubmit}
                className="w-full rounded-lg bg-[#B6F34A] px-3 py-2 text-xs font-bold text-[#0B111E] hover:brightness-105 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer"
              >
                {submitting ? 'Submitting…' : 'Lock Prediction'}
              </button>
            </div>
          )}

          {feedback && (
            <div
              role="status"
              aria-live="polite"
              className={`rounded-lg border px-3 py-2 text-xs ${
                feedback.kind === 'ok'
                  ? 'border-[#B6F34A]/40 bg-[#B6F34A]/10 text-[#F1F5F9]'
                  : 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#FCA5A5]'
              }`}
            >
              {feedback.text}
            </div>
          )}

          {/* Community sentiment — strictly hidden while open */}
          {windowStatus.status !== 'open' && windowStatus.sentiment && (
            <div className="border-t border-[#24324B] pt-3 space-y-1.5">
              <div className="flex items-center justify-between text-[11px] text-[#94A3B8]">
                <span className="font-semibold text-[#F1F5F9]">Community Sentiment</span>
                <span className="font-mono">{windowStatus.sentiment.totalVotes} votes</span>
              </div>
              {windowStatus.sentiment.totalVotes === 0 ? (
                <p className="text-[11px] text-[#94A3B8]">No predictions submitted for this over.</p>
              ) : (
                <div className="space-y-1.5">
                  {BUCKETS.map((b) => {
                    const pct = windowStatus.sentiment!.percentages[b.value]
                    return (
                      <div key={b.value} className="space-y-0.5">
                        <div className="flex justify-between font-mono text-[11px] text-[#94A3B8]">
                          <span>{b.label}</span>
                          <span>{pct.toFixed(1)}%</span>
                        </div>
                        <div className="h-1.5 w-full rounded-full bg-[#151F30] overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[#B6F34A]"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Personal history */}
      {user && mine && (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
            Your Recent Predictions
          </h3>
          {mine.predictions.length === 0 ? (
            <p className="text-xs text-[#94A3B8]">No predictions yet. Pick the next open over!</p>
          ) : (
            <ul className="divide-y divide-[#24324B]/70 max-h-48 overflow-y-auto pr-1">
              {mine.predictions.slice(0, 10).map((pred) => {
                const badge = resultBadge(pred)
                return (
                  <li key={pred.id} className="flex items-center justify-between gap-2 py-2 text-xs">
                    <div className="min-w-0">
                      <span className="font-mono text-[#F1F5F9]">
                        C{pred.cycleId} I{pred.innings} Ov {pred.over + 1}
                      </span>
                      <span className="ml-2 text-[#94A3B8]">
                        Pick <strong className="text-[#F1F5F9]">{pred.bucket}</strong>
                        {pred.actualRuns !== null && ` · Actual ${pred.actualRuns}`}
                      </span>
                    </div>
                    <span
                      className={`shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${badge.className}`}
                    >
                      {badge.text}
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
