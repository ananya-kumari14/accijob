import type { BallEvent, MatchScorecard, MatchSummary } from '../../types/match'

interface MatchPulseInsightProps {
  match: MatchSummary
  scorecard: MatchScorecard | null
  balls: BallEvent[]
}

/**
 * Deterministic editorial match insight connecting scoreboard, commentary,
 * and analytics. Uses verified stored state only — zero fabricated claims.
 */
export function MatchPulseInsight({
  match,
  scorecard,
  balls,
}: MatchPulseInsightProps) {
  const inningsBalls = balls.filter(
    (b) => b.cycleId === match.cycleId && b.innings === match.innings,
  )

  let insight: string | null = null
  if (match.chase && match.chase.remainingBalls > 0) {
    insight = `${match.chase.remainingRuns} runs required from ${match.chase.remainingBalls} legal deliveries (RRR ${match.chase.requiredRunRate.toFixed(2)}).`
  } else if (scorecard && scorecard.partnership.runs >= 25) {
    insight = `Current partnership has reached ${scorecard.partnership.runs} runs from ${scorecard.partnership.legalBalls} legal balls.`
  } else if (scorecard) {
    const completed = scorecard.overs.filter(
      (o) =>
        o.cycleId === match.cycleId &&
        o.innings === match.innings &&
        o.status === 'completed',
    )
    if (completed.length >= 3) {
      const last3 = completed.slice(-3)
      const runsLast3 = last3.reduce((s, o) => s + o.totalRuns, 0)
      insight = `${runsLast3} runs scored across the last 3 completed overs.`
    }
  }

  if (!insight && inningsBalls.length === 0) {
    insight = 'Waiting for the first delivery of this innings.'
  } else if (!insight) {
    const wkts = inningsBalls.filter((b) => b.isWicket).length
    insight = `${match.score.runs}/${match.score.wickets} after ${match.score.overs} overs · ${wkts} wicket(s) in recent window.`
  }

  return (
    <div
      aria-label="Match Pulse insight"
      className="flex items-center gap-3 rounded-xl border border-[#253340] bg-[#141D24] px-4 py-3 text-xs sm:text-sm"
    >
      <span className="shrink-0 rounded-md bg-[#19C987]/15 border border-[#19C987]/40 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-[#19C987]">
        Pulse
      </span>
      <p className="text-[#F1F5F9] leading-snug">{insight}</p>
    </div>
  )
}
