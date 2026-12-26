import type { BallEvent, MatchSummary } from '../../types/match'
import { getDeliveryBadge } from './deliveryBadge'

interface CurrentOverStripProps {
  match: MatchSummary
  balls: BallEvent[]
}

export function CurrentOverStrip({ match, balls }: CurrentOverStripProps) {
  const currentOverIndex = Math.floor(match.score.legalBalls / 6)
  const overBalls = balls.filter(
    (b) =>
      b.cycleId === match.cycleId &&
      b.innings === match.innings &&
      b.over === currentOverIndex,
  )

  const legalCount = overBalls.filter((b) => b.isLegal).length
  const remainingSlots = Math.max(0, 6 - legalCount)

  return (
    <section
      aria-label="Current over deliveries"
      className="rounded-2xl border border-[#253340] bg-[#141D24] px-6 py-5 sm:px-7 sm:py-6"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xs font-bold uppercase tracking-wider text-[#F1F5F9]">
          This Over ({currentOverIndex + 1})
        </h2>
        <span className="font-mono text-xs text-[#94A3B8]">
          {overBalls.reduce((sum, b) => sum + b.totalRuns, 0)} runs · {legalCount}/6 legal balls
        </span>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        {overBalls.map((ball) => {
          const badge = getDeliveryBadge(ball)
          return (
            <span
              key={ball.seq}
              title={`Seq #${ball.seq}: ${ball.commentary}`}
              className={`inline-flex h-10 min-w-10 items-center justify-center rounded-full border px-2.5 font-mono text-xs font-semibold ${badge.className}`}
            >
              {badge.label}
            </span>
          )
        })}

        {Array.from({ length: remainingSlots }).map((_, idx) => (
          <span
            key={`empty-${idx}`}
            aria-hidden="true"
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-dashed border-[#253340] bg-[#0B1015]/50 text-[10px] text-[#94A3B8]"
          />
        ))}
      </div>
    </section>
  )
}
