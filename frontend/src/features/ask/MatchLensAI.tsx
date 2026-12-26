import { useState, type FormEvent } from 'react'
import { ApiError, askApi, type AskResponse } from '../../services/api'

interface MatchLensAIProps {
  matchId: string
  innings: number
  currentSeq: number
}

export function MatchLensAI({ matchId, innings, currentSeq }: MatchLensAIProps) {
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<AskResponse | null>(null)
  const [lastAsked, setLastAsked] = useState('')
  const [showEvidence, setShowEvidence] = useState(false)

  const suggestions =
    innings === 2
      ? [
          'How many runs are required?',
          'What is the required run rate?',
          'How many legal deliveries remain?',
        ]
      : [
          'Who is the top scorer?',
          'Which over produced the most runs?',
          'Who has taken the most wickets?',
        ]

  const runQuery = async (q: string) => {
    const trimmed = q.trim()
    if (!trimmed || loading) return
    setLoading(true)
    setError(null)
    setLastAsked(trimmed)
    try {
      const res = await askApi.ask(matchId, trimmed)
      setResult(res)
      setShowEvidence(false)
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to query match intelligence right now.',
      )
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    void runQuery(question)
  }

  const isStale = result !== null && currentSeq > result.asOfSeq

  return (
    <section
      aria-label="MatchLens AI grounded Q&A"
      className="rounded-xl border border-[#24324B] bg-[#151F30] p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-[#F1F5F9]">MatchLens AI</h2>
          <p className="text-xs text-[#94A3B8]">
            Grounded answers backed strictly by verified MongoDB match data.
          </p>
        </div>
        <span className="rounded-md border border-[#B6F34A]/40 bg-[#B6F34A]/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#B6F34A]">
          Evidence Verified
        </span>
      </div>

      {/* Suggested state-aware questions */}
      <div className="flex flex-wrap gap-1.5">
        {suggestions.map((s) => (
          <button
            key={s}
            type="button"
            disabled={loading}
            onClick={() => {
              setQuestion(s)
              void runQuery(s)
            }}
            className="rounded-full border border-[#24324B] bg-[#0B111E] px-2.5 py-1 text-[11px] text-[#94A3B8] hover:border-[#B6F34A]/60 hover:text-[#F1F5F9] disabled:opacity-50 transition cursor-pointer"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Question form */}
      <form onSubmit={handleSubmit} className="flex gap-2">
        <input
          type="text"
          value={question}
          maxLength={300}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about score, top scorer, run rate, overs…"
          aria-label="Ask the match"
          disabled={loading}
          className="flex-1 rounded-lg border border-[#24324B] bg-[#0B111E] px-3 py-2 text-xs text-[#F1F5F9] placeholder-[#94A3B8]/60 focus:border-[#B6F34A] focus:outline-none"
        />
        <button
          type="submit"
          disabled={!question.trim() || loading}
          className="shrink-0 rounded-lg bg-[#B6F34A] px-3.5 py-2 text-xs font-bold text-[#0B111E] hover:brightness-105 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer"
        >
          {loading ? '…' : 'Ask'}
        </button>
      </form>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-xs text-[#FCA5A5]"
        >
          {error}
        </div>
      )}

      {result && (
        <div className="rounded-lg border border-[#24324B] bg-[#0B111E] p-3.5 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono text-[#94A3B8]">
            <span>
              Cycle {result.matchCycle} · Inn {result.innings} · As of seq #{result.asOfSeq}
              {isStale && (
                <span className="ml-1.5 text-amber-300">(Historical snapshot)</span>
              )}
            </span>
            {isStale && lastAsked && (
              <button
                type="button"
                onClick={() => void runQuery(lastAsked)}
                className="text-[#B6F34A] hover:underline cursor-pointer"
              >
                Refresh
              </button>
            )}
          </div>

          <p className="text-sm leading-relaxed text-[#F1F5F9]">{result.answer}</p>

          {result.evidence.length > 0 && (
            <div>
              <button
                type="button"
                aria-expanded={showEvidence}
                onClick={() => setShowEvidence((v) => !v)}
                className="font-mono text-[11px] font-semibold text-[#B6F34A] hover:underline cursor-pointer"
              >
                {showEvidence ? 'Hide match evidence' : 'View match evidence'}
              </button>
              {showEvidence && (
                <dl className="mt-2 grid grid-cols-2 gap-2 border-t border-[#24324B] pt-2 text-xs">
                  {result.evidence.map((ev) => (
                    <div key={ev.label} className="rounded bg-[#151F30] px-2.5 py-1.5">
                      <dt className="text-[10px] text-[#94A3B8]">{ev.label}</dt>
                      <dd className="font-mono font-semibold text-[#F1F5F9]">
                        {String(ev.value)}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
