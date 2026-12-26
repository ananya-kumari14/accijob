import { useState } from 'react'
import type { MatchScorecard } from '../../types/match'

interface ScorecardPanelProps {
  scorecard: MatchScorecard
}

export function ScorecardPanel({ scorecard }: ScorecardPanelProps) {
  const [expanded, setExpanded] = useState(true)

  return (
    <section
      aria-label="Detailed scorecard"
      className="rounded-2xl border border-[#253340] bg-[#141D24]"
    >
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        aria-expanded={expanded}
        className="flex w-full items-center justify-between px-6 py-5 sm:px-7 text-left cursor-pointer hover:bg-[#1B2731]/50 transition rounded-2xl"
      >
        <div>
          <h2 className="text-sm font-bold text-[#F1F5F9]">Detailed Scorecard</h2>
          <p className="text-xs text-[#94A3B8]">
            Cycle {scorecard.cycleId} · Partnership: {scorecard.partnership.runs} runs (
            {scorecard.partnership.legalBalls} balls) · Extras: {scorecard.extras.total}
          </p>
        </div>
        <span className="font-mono text-xs font-semibold text-[#B6F34A]">
          {expanded ? 'Hide' : 'Show'}
        </span>
      </button>

      {expanded && (
        <div className="border-t border-[#253340] px-6 pb-7 pt-5 sm:px-7 space-y-7">
          {/* Innings summary chips */}
          <div className="flex flex-wrap gap-3">
            {scorecard.inningsScores.map((inn) => (
              <div
                key={inn.innings}
                className="rounded-lg border border-[#24324B] bg-[#0B111E] px-3.5 py-2"
              >
                <span className="text-[10px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                  Innings {inn.innings} · {inn.battingTeam}
                </span>
                <p className="font-mono text-sm font-bold text-[#F1F5F9]">
                  {inn.runs}/{inn.wickets}{' '}
                  <span className="text-[#94A3B8] font-normal">({inn.overs} ov · RR {inn.runRate.toFixed(2)})</span>
                </p>
              </div>
            ))}
          </div>

          {/* Batting table */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
              Batting — {scorecard.battingTeam}
            </h3>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-xs sm:text-sm">
                <thead className="border-b border-[#24324B] text-[11px] uppercase tracking-wider text-[#94A3B8]">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Batter</th>
                    <th className="py-2 px-2 text-right font-medium">R</th>
                    <th className="py-2 px-2 text-right font-medium">B</th>
                    <th className="py-2 px-2 text-right font-medium">4s</th>
                    <th className="py-2 px-2 text-right font-medium">6s</th>
                    <th className="py-2 pl-2 text-right font-medium">SR</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#24324B]/60 font-mono">
                  {scorecard.batting.map((b) => (
                    <tr key={b.id}>
                      <td className="py-2 pr-3 font-sans text-[#F1F5F9]">
                        <span className="font-medium">
                          {b.shortName}
                          {b.isStriker ? ' *' : ''}
                        </span>
                        <span className="block text-[11px] text-[#94A3B8]">
                          {b.isOut ? b.dismissal : 'not out'}
                        </span>
                      </td>
                      <td className="py-2 px-2 text-right font-bold text-[#F1F5F9]">{b.runs}</td>
                      <td className="py-2 px-2 text-right text-[#94A3B8]">{b.balls}</td>
                      <td className="py-2 px-2 text-right text-[#94A3B8]">{b.fours}</td>
                      <td className="py-2 px-2 text-right text-[#94A3B8]">{b.sixes}</td>
                      <td className="py-2 pl-2 text-right text-[#94A3B8]">{b.strikeRate.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-[#94A3B8] font-mono">
              Extras: {scorecard.extras.total} (wd {scorecard.extras.wides}, nb{' '}
              {scorecard.extras.noBalls}, b {scorecard.extras.byes}, lb {scorecard.extras.legByes})
            </p>
          </div>

          {/* Bowling table */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#94A3B8]">
              Bowling — {scorecard.bowlingTeam}
            </h3>
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-xs sm:text-sm">
                <thead className="border-b border-[#24324B] text-[11px] uppercase tracking-wider text-[#94A3B8]">
                  <tr>
                    <th className="py-2 pr-3 font-medium">Bowler</th>
                    <th className="py-2 px-2 text-right font-medium">O</th>
                    <th className="py-2 px-2 text-right font-medium">R</th>
                    <th className="py-2 px-2 text-right font-medium">W</th>
                    <th className="py-2 pl-2 text-right font-medium">Econ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#24324B]/60 font-mono">
                  {scorecard.bowling.map((bw) => (
                    <tr key={bw.id}>
                      <td className="py-2 pr-3 font-sans font-medium text-[#F1F5F9]">
                        {bw.shortName}
                        {bw.isCurrentBowler ? ' *' : ''}
                      </td>
                      <td className="py-2 px-2 text-right text-[#94A3B8]">{bw.overs}</td>
                      <td className="py-2 px-2 text-right text-[#94A3B8]">{bw.runsConceded}</td>
                      <td className="py-2 px-2 text-right font-bold text-[#F1F5F9]">{bw.wickets}</td>
                      <td className="py-2 pl-2 text-right text-[#94A3B8]">{bw.economy.toFixed(2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
