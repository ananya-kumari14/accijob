import type { BallEvent } from '../../types/match'
import { getDeliveryBadge } from './deliveryBadge'

interface BallTimelineProps {
  balls: BallEvent[]
}

export function BallTimeline({ balls }: BallTimelineProps) {
  const reversed = [...balls].reverse()

  return (
    <section
      aria-label="Ball-by-ball timeline"
      className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 sm:p-7"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-[#F1F5F9]">Ball-by-Ball Feed</h2>
        <span className="rounded-md border border-[#253340] bg-[#0B1015] px-2.5 py-1 text-[10px] font-mono text-[#94A3B8]">
          Template commentary (non-AI)
        </span>
      </div>

      {reversed.length === 0 ? (
        <p className="mt-5 text-sm text-[#94A3B8]">
          No deliveries committed yet. Waiting for the simulator…
        </p>
      ) : (
        <ul className="mt-5 divide-y divide-[#253340] max-h-[36rem] overflow-y-auto pr-2">
          {reversed.map((ball) => {
            const badge = getDeliveryBadge(ball)
            const overLabel = `${ball.over}.${(ball.legalBallsBefore % 6) + (ball.isLegal ? 1 : 0)}`
            return (
              <li key={ball.seq} className="flex items-start gap-4 py-4">
                <div className="flex flex-col items-center gap-1 shrink-0 pt-0.5">
                  <span
                    className={`inline-flex h-8 min-w-8 items-center justify-center rounded-full border px-1.5 font-mono text-xs font-semibold ${badge.className}`}
                  >
                    {badge.label}
                  </span>
                  <span className="font-mono text-[10px] text-[#94A3B8]">
                    {overLabel}
                  </span>
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-[#94A3B8]">
                      #{ball.seq} · C{ball.cycleId} · I{ball.innings} ·{' '}
                      <strong className="text-[#F1F5F9]">
                        {ball.scoreAfter.battingTeam} {ball.scoreAfter.runs}/
                        {ball.scoreAfter.wickets}
                      </strong>{' '}
                      ({ball.scoreAfter.overs})
                    </span>
                  </div>
                  <p className="mt-1 text-sm leading-snug text-[#F1F5F9]">
                    {ball.commentary}
                  </p>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
