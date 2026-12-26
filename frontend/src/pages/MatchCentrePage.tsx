import { useState } from 'react'
import { useMatchWebSocket } from '../hooks/useMatchWebSocket'
import { BallTimeline } from '../features/match/BallTimeline'
import { CurrentOverStrip } from '../features/match/CurrentOverStrip'
import { LiveScoreboard } from '../features/match/LiveScoreboard'
import { MatchPulse } from '../features/match/MatchPulse'
import { ScorecardPanel } from '../features/match/ScorecardPanel'
import { MatchLensAI } from '../features/ask/MatchLensAI'
import { FanStandChat } from '../features/chat/FanStandChat'
import { LeaderboardPanel } from '../features/predictions/LeaderboardPanel'
import { PredictionArena } from '../features/predictions/PredictionArena'
import type { LeaderboardEntry } from '../types/prediction'

export function MatchCentrePage({ matchId = 'demo' }: { matchId?: string }) {
  const {
    match,
    scorecard,
    balls,
    loading,
    error,
    lastUpdatedAt,
    status,
    recoveredCount,
    lastAppliedSeq,
    latestChatMessage,
  } = useMatchWebSocket(matchId)
  const [myStanding, setMyStanding] = useState<LeaderboardEntry | null>(null)

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10 space-y-6">
      {loading && !match && (
        <div className="flex items-center gap-3 rounded-xl border border-[#24324B] bg-[#151F30] px-5 py-6 text-sm text-[#94A3B8]">
          <span className="h-2.5 w-2.5 rounded-full bg-[#B6F34A] animate-pulse" aria-hidden="true" />
          Loading live simulated match data…
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-[#EF4444]/40 bg-[#EF4444]/10 px-5 py-4 text-sm text-[#F1F5F9]"
        >
          {error}
        </div>
      )}

      {match && (
        <>
          <LiveScoreboard
            match={match}
            lastUpdatedAt={lastUpdatedAt}
            connectionStatus={status}
            recoveredCount={recoveredCount}
          />

          <CurrentOverStrip match={match} balls={balls} />

          <div className="grid gap-6 lg:grid-cols-12">
            <div className="space-y-6 lg:col-span-7">
              {scorecard && (
                <MatchPulse
                  overs={scorecard.overs}
                  balls={balls}
                  cycleId={match.cycleId}
                  innings={match.innings}
                />
              )}
              {scorecard && <ScorecardPanel scorecard={scorecard} />}
            </div>

            <div className="space-y-6 lg:col-span-5">
              <PredictionArena
                matchId={matchId}
                refreshToken={lastAppliedSeq}
                onStandingUpdate={setMyStanding}
              />
              <LeaderboardPanel
                matchId={matchId}
                refreshToken={lastAppliedSeq}
                myStanding={myStanding}
              />
              <BallTimeline balls={balls} />
              <FanStandChat
                matchId={matchId}
                latestWsMessage={latestChatMessage}
                recentBalls={balls}
                isLiveReconnectTick={status === 'live'}
              />
              <MatchLensAI
                matchId={matchId}
                innings={match.innings}
                currentSeq={lastAppliedSeq}
              />
            </div>
          </div>
        </>
      )}
    </main>
  )
}
