import { useEffect, useState } from 'react'
import { useAuth } from '../../hooks/useAuth'
import { predictionApi } from '../../services/api'
import type { LeaderboardEntry } from '../../types/prediction'

interface LeaderboardPanelProps {
  matchId: string
  refreshToken: number
  myStanding?: LeaderboardEntry | null
}

export function LeaderboardPanel({
  matchId,
  refreshToken,
  myStanding,
}: LeaderboardPanelProps) {
  const { user } = useAuth()
  const [entries, setEntries] = useState<LeaderboardEntry[]>([])
  const [cycleId, setCycleId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    predictionApi
      .getLeaderboard(matchId, 'cycle')
      .then((res) => {
        if (!active) return
        setEntries(res.entries)
        setCycleId(res.cycleId)
      })
      .catch(() => {
        // Keep last good leaderboard on transient failure.
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [matchId, refreshToken])

  const myRowVisible = user ? entries.some((e) => e.userId === user.id) : true

  return (
    <section
      aria-label="Live leaderboard"
      className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 sm:p-7 space-y-4"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-bold text-[#F1F5F9]">Leaderboard</h2>
        <span className="rounded-md border border-[#24324B] bg-[#0B111E] px-2 py-0.5 font-mono text-[10px] text-[#94A3B8]">
          {cycleId !== null ? `Cycle ${cycleId}` : 'Current cycle'}
        </span>
      </div>

      {loading && entries.length === 0 ? (
        <p className="text-xs text-[#94A3B8]">Loading standings…</p>
      ) : entries.length === 0 ? (
        <p className="text-xs text-[#94A3B8]">
          No settled predictions in this cycle yet. Be the first on the board!
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#24324B] text-[10px] uppercase tracking-wider text-[#94A3B8]">
              <tr>
                <th className="py-1.5 pr-2 font-medium">#</th>
                <th className="py-1.5 pr-2 font-medium">Fan</th>
                <th className="py-1.5 px-2 text-right font-medium">Pts</th>
                <th className="py-1.5 px-2 text-right font-medium">Acc</th>
                <th className="py-1.5 pl-2 text-right font-medium">Streak</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#24324B]/60 font-mono">
              {entries.slice(0, 10).map((row) => {
                const isMe = user?.id === row.userId
                return (
                  <tr
                    key={row.userId}
                    className={isMe ? 'bg-[#B6F34A]/10 text-[#F1F5F9]' : 'text-[#F1F5F9]'}
                  >
                    <td className="py-2 pr-2 font-bold text-[#B6F34A]">{row.rank}</td>
                    <td className="py-2 pr-2 font-sans font-medium truncate max-w-32">
                      {row.name}
                      {isMe && <span className="ml-1 text-[10px] text-[#B6F34A]">(You)</span>}
                    </td>
                    <td className="py-2 px-2 text-right font-bold">{row.totalPoints}</td>
                    <td className="py-2 px-2 text-right text-[#94A3B8]">
                      {row.accuracy.toFixed(0)}%
                    </td>
                    <td className="py-2 pl-2 text-right text-[#94A3B8]">{row.streak}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Show current user's rank even if outside the visible top 10 */}
      {user && myStanding && !myRowVisible && (
        <div className="rounded-lg border border-[#B6F34A]/30 bg-[#B6F34A]/10 px-3 py-2 flex items-center justify-between text-xs font-mono">
          <span className="font-sans text-[#F1F5F9]">
            Your Rank: <strong className="text-[#B6F34A]">#{myStanding.rank}</strong>
          </span>
          <span className="text-[#F1F5F9]">
            {myStanding.totalPoints} pts · {myStanding.accuracy.toFixed(0)}%
          </span>
        </div>
      )}
    </section>
  )
}
