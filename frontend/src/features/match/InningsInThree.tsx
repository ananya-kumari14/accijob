import { useEffect, useState } from 'react'

interface InningsSummaryRecord {
  matchId: string
  cycleId: number
  innings: number
  finalSeq: number
  highlights: string[]
  source: 'ai' | 'fallback'
  status: string
  generatedAt: string
}

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/$/, '')

export function InningsInThree({
  matchId,
  cycleId,
  innings,
}: {
  matchId: string
  cycleId: number
  innings: number
}) {
  const [summaries, setSummaries] = useState<InningsSummaryRecord[]>([])

  useEffect(() => {
    let active = true
    fetch(`${API_BASE_URL}/api/matches/${encodeURIComponent(matchId)}/summaries`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data: { summaries?: InningsSummaryRecord[] } | null) => {
        if (!active || !data?.summaries) return
        setSummaries(data.summaries)
      })
      .catch(() => {
        // Non-critical optional card; fail silently without disturbing scoreboard.
      })
    return () => {
      active = false
    }
  }, [matchId, cycleId, innings])

  if (summaries.length === 0) return null

  return (
    <section
      aria-label="The Innings in 3 highlights"
      className="rounded-xl border border-[#253340] bg-[#141D24] p-5 space-y-4"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-bold text-[#F1F5F9]">The Innings in 3</h2>
        <span className="font-mono text-[10px] text-[#94A3B8]">Verified Highlights</span>
      </div>

      {summaries.map((sum) => (
        <div
          key={`${sum.cycleId}-${sum.innings}`}
          className="rounded-lg border border-[#253340] bg-[#0B1015] p-3.5 space-y-2"
        >
          <div className="flex items-center justify-between text-[10px] font-mono text-[#94A3B8]">
            <span>
              Cycle {sum.cycleId} · Innings {sum.innings} (as of #{sum.finalSeq})
            </span>
            <span className={sum.source === 'ai' ? 'text-[#19C987]' : 'text-[#EABF59]'}>
              {sum.source === 'ai' ? 'AI Summary' : 'Deterministic Fallback'}
            </span>
          </div>
          <ol className="list-decimal list-inside space-y-1 text-xs text-[#F1F5F9] leading-relaxed">
            {sum.highlights.map((h, idx) => (
              <li key={idx}>{h}</li>
            ))}
          </ol>
        </div>
      ))}
    </section>
  )
}
