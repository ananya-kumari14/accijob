import type { BallEvent, OverRecord } from '../../types/match'

interface MatchPulseProps {
  overs: OverRecord[]
  balls: BallEvent[]
  cycleId: number
  innings: number
}

export function MatchPulse({ overs, balls, cycleId, innings }: MatchPulseProps) {
  const inningsBalls = balls.filter(
    (b) => b.cycleId === cycleId && b.innings === innings,
  )
  const inningsOvers = overs.filter(
    (o) => o.cycleId === cycleId && o.innings === innings,
  )

  const maxRuns = Math.max(12, ...inningsOvers.map((o) => o.totalRuns))
  const totalFours = inningsBalls.filter((b) => b.runsOffBat === 4).length
  const totalSixes = inningsBalls.filter((b) => b.runsOffBat === 6).length
  const recentSix = inningsBalls.slice(-6)
  const recentMomentumRuns = recentSix.reduce((s, b) => s + b.totalRuns, 0)

  const wicketsByOver = new Map<number, number>()
  for (const b of inningsBalls) {
    if (b.isWicket) {
      wicketsByOver.set(b.over, (wicketsByOver.get(b.over) ?? 0) + 1)
    }
  }

  return (
    <section
      aria-label="Match Pulse statistics"
      className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 sm:p-7"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-[#F1F5F9]">Match Pulse</h2>
          <p className="text-xs text-[#94A3B8]">
            Runs per over &amp; momentum computed from persisted MongoDB deliveries.
          </p>
        </div>
        <div className="flex items-center gap-3 font-mono text-xs text-[#94A3B8]">
          <span>
            Last 6 balls:{' '}
            <strong className="text-[#B6F34A]">{recentMomentumRuns} runs</strong>
          </span>
          <span>4s: <strong className="text-[#F1F5F9]">{totalFours}</strong></span>
          <span>6s: <strong className="text-[#F1F5F9]">{totalSixes}</strong></span>
        </div>
      </div>

      {inningsOvers.length === 0 ? (
        <p className="mt-5 text-sm text-[#94A3B8]">
          Waiting for committed over data…
        </p>
      ) : (
        <div className="mt-5 flex items-end gap-2 overflow-x-auto pb-2" role="list">
          {inningsOvers.map((over) => {
            const heightPct = Math.max(8, Math.round((over.totalRuns / maxRuns) * 100))
            const wickets = wicketsByOver.get(over.over) ?? 0
            const isActive = over.status === 'locked' || over.status === 'open'

            return (
              <div
                key={`${over.cycleId}-${over.innings}-${over.over}`}
                role="listitem"
                className="flex min-w-9 flex-1 flex-col items-center gap-1.5"
              >
                <div className="flex h-3 items-center gap-0.5">
                  {Array.from({ length: Math.min(3, wickets) }).map((_, i) => (
                    <span
                      key={i}
                      className="h-2 w-2 rounded-full bg-[#EF4444]"
                      title="Wicket in this over"
                    />
                  ))}
                </div>
                <span className="font-mono text-[11px] font-semibold text-[#F1F5F9]">
                  {over.totalRuns}
                </span>
                <div className="flex h-24 w-full max-w-8 items-end rounded-md bg-[#0B111E] p-0.5">
                  <div
                    className={`w-full rounded-sm transition-all duration-300 ${
                      isActive ? 'bg-[#B6F34A]' : 'bg-[#B6F34A]/55'
                    }`}
                    style={{ height: `${heightPct}%` }}
                  />
                </div>
                <span className="font-mono text-[10px] text-[#94A3B8]">
                  Ov {over.over + 1}
                </span>
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}
