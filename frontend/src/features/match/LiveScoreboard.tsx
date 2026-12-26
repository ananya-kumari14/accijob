import { ConnectionStatusBadge } from '../../components/ConnectionStatusBadge'
import type { ConnectionStatus } from '../../hooks/useMatchWebSocket'
import type { MatchSummary } from '../../types/match'

interface LiveScoreboardProps {
  match: MatchSummary
  lastUpdatedAt: string | null
  connectionStatus: ConnectionStatus
  recoveredCount: number | null
}

export function LiveScoreboard({
  match,
  lastUpdatedAt,
  connectionStatus,
  recoveredCount,
}: LiveScoreboardProps) {
  const battingTeamObj =
    match.battingTeam === match.teamA.id ? match.teamA : match.teamB
  const bowlingTeamObj =
    match.bowlingTeam === match.teamA.id ? match.teamA : match.teamB

  const formattedUpdated = lastUpdatedAt
    ? new Date(lastUpdatedAt).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      })
    : '—'

  return (
    <section
      aria-label="Live scoreboard"
      className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 sm:p-8 lg:p-9"
    >
      {/* Top status strip */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#253340] pb-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#B6F34A]/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-[#B6F34A]">
            <span className="h-1.5 w-1.5 rounded-full bg-[#B6F34A] animate-pulse" aria-hidden="true" />
            Simulated Live
          </span>
          <span className="rounded-md border border-[#24324B] bg-[#0B111E] px-2 py-0.5 font-mono text-[11px] text-[#94A3B8]">
            Cycle {match.cycleId} · Inn {match.innings}
          </span>
          {match.isFreeHit && (
            <span className="rounded-md bg-amber-500/20 border border-amber-400/50 px-2 py-0.5 text-[11px] font-bold uppercase text-amber-300">
              Free Hit
            </span>
          )}
        </div>
        <ConnectionStatusBadge
          status={connectionStatus}
          recoveredCount={recoveredCount}
        />
      </div>

      {/* Main score row */}
      <div className="mt-7 flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
            {match.teamA.name} vs {match.teamB.name} · T20 (Simulated)
          </p>
          <div className="mt-1.5 flex items-baseline gap-3">
            <span className="text-lg font-bold text-[#B6F34A]">
              {battingTeamObj.shortName}
            </span>
            <span
              key={`${match.score.runs}-${match.score.wickets}`}
              className="font-display animate-score-pop text-5xl font-extrabold tracking-tight text-[#F1F5F9] sm:text-6xl leading-none"
            >
              {match.score.runs}/{match.score.wickets}
            </span>
            <span className="font-mono text-base font-semibold text-[#94A3B8] sm:text-lg">
              ({match.score.overs} / {match.maxOvers}.0 ov)
            </span>
          </div>
          <p className="mt-1 text-xs text-[#94A3B8]">
            Bowling: <span className="text-[#F1F5F9] font-medium">{bowlingTeamObj.name}</span>
          </p>
        </div>

        <div className="flex flex-wrap gap-3 sm:justify-end">
          <div className="rounded-xl border border-[#24324B] bg-[#0B111E] px-3.5 py-2 text-right">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
              CRR
            </p>
            <p className="font-mono text-lg font-bold tabular-nums text-[#F1F5F9]">
              {match.score.runRate.toFixed(2)}
            </p>
          </div>
          {match.chase && (
            <>
              <div className="rounded-xl border border-[#24324B] bg-[#0B111E] px-3.5 py-2 text-right">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                  Target
                </p>
                <p className="font-mono text-lg font-bold tabular-nums text-[#B6F34A]">
                  {match.chase.target}
                </p>
              </div>
              <div className="rounded-xl border border-[#24324B] bg-[#0B111E] px-3.5 py-2 text-right">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                  RRR
                </p>
                <p className="font-mono text-lg font-bold tabular-nums text-[#F1F5F9]">
                  {match.chase.requiredRunRate.toFixed(2)}
                </p>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Chase banner */}
      {match.chase && (
        <div className="mt-4 rounded-lg border border-[#B6F34A]/30 bg-[#B6F34A]/10 px-3.5 py-2 text-xs sm:text-sm font-medium text-[#F1F5F9]">
          <span className="font-bold text-[#B6F34A]">{battingTeamObj.shortName}</span> need{' '}
          <span className="font-mono font-bold">{match.chase.remainingRuns}</span> runs from{' '}
          <span className="font-mono font-bold">{match.chase.remainingBalls}</span> balls
        </div>
      )}

      {/* Previous cycle result banner */}
      {match.lastResult && (
        <div className="mt-3 rounded-lg border border-[#24324B] bg-[#0B111E] px-3.5 py-2 text-xs text-[#94A3B8]">
          Previous cycle (#{match.lastResult.cycleId}):{' '}
          <span className="font-semibold text-[#F1F5F9]">{match.lastResult.summary}</span>
        </div>
      )}

      {/* Active players strip */}
      <div className="mt-7 grid gap-4 border-t border-[#253340] pt-6 sm:grid-cols-3">
        <div className="rounded-xl border border-[#253340] bg-[#0B1015] px-4 py-3.5">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-[#B6F34A]">
            Striker *
          </p>
          <p className="mt-0.5 text-sm font-semibold text-[#F1F5F9] truncate">
            {match.striker.shortName}
          </p>
          <p className="font-mono text-xs text-[#94A3B8]">
            {match.striker.runs} ({match.striker.balls}) · SR {match.striker.strikeRate.toFixed(1)}
          </p>
        </div>

        <div className="rounded-lg border border-[#24324B] bg-[#0B111E] px-3.5 py-2.5">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
            Non-Striker
          </p>
          <p className="mt-0.5 text-sm font-semibold text-[#F1F5F9] truncate">
            {match.nonStriker.shortName}
          </p>
          <p className="font-mono text-xs text-[#94A3B8]">
            {match.nonStriker.runs} ({match.nonStriker.balls}) · SR {match.nonStriker.strikeRate.toFixed(1)}
          </p>
        </div>

        <div className="rounded-lg border border-[#24324B] bg-[#0B111E] px-3.5 py-2.5">
          <p className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
            Bowler
          </p>
          <p className="mt-0.5 text-sm font-semibold text-[#F1F5F9] truncate">
            {match.bowler.shortName}
          </p>
          <p className="font-mono text-xs text-[#94A3B8]">
            {match.bowler.wickets}/{match.bowler.runsConceded} ({match.bowler.overs}) · Econ{' '}
            {match.bowler.economy.toFixed(2)}
          </p>
        </div>
      </div>

      {/* Footer metadata */}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[#94A3B8]">
        <span>Seq #{match.lastSeq} · WebSocket live feed</span>
        <span>Last update: {formattedUpdated}</span>
      </div>
    </section>
  )
}
