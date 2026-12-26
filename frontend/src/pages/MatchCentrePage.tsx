import { useState } from 'react'
import { MatchSkeleton } from '../components/MatchSkeleton'
import { MatchLensAI } from '../features/ask/MatchLensAI'
import { FanStandChat } from '../features/chat/FanStandChat'
import { BallTimeline } from '../features/match/BallTimeline'
import { CurrentOverStrip } from '../features/match/CurrentOverStrip'
import { InningsInThree } from '../features/match/InningsInThree'
import { LiveScoreboard } from '../features/match/LiveScoreboard'
import { MatchPulse } from '../features/match/MatchPulse'
import { MatchPulseInsight } from '../features/match/MatchPulseInsight'
import { ScorecardPanel } from '../features/match/ScorecardPanel'
import { LeaderboardPanel } from '../features/predictions/LeaderboardPanel'
import { PredictionArena } from '../features/predictions/PredictionArena'
import { useMatchWebSocket } from '../hooks/useMatchWebSocket'
import type { LeaderboardEntry } from '../types/prediction'

type MobileTab = 'live' | 'scorecard' | 'arena' | 'chat' | 'ask'

const MOBILE_TABS: { id: MobileTab; label: string }[] = [
  { id: 'live', label: 'Live' },
  { id: 'scorecard', label: 'Scorecard' },
  { id: 'arena', label: 'Arena' },
  { id: 'chat', label: 'Chat' },
  { id: 'ask', label: 'Ask AI' },
]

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
  const [activeTab, setActiveTab] = useState<MobileTab>('live')

  return (
    <main className="mx-auto max-w-6xl px-3.5 py-6 pb-24 sm:px-6 sm:py-8 lg:pb-10 space-y-5">
      {loading && !match && <MatchSkeleton />}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-[#EF5350]/40 bg-[#EF5350]/10 px-5 py-4 text-sm text-[#F1F5F9]"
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

          <MatchPulseInsight match={match} scorecard={scorecard} balls={balls} />

          {/* Mobile content switching (< lg); desktop always displays full broadcast grid */}
          <div className="lg:hidden space-y-5">
            {activeTab === 'live' && (
              <>
                <CurrentOverStrip match={match} balls={balls} />
                <BallTimeline balls={balls} />
                {scorecard && (
                  <MatchPulse
                    overs={scorecard.overs}
                    balls={balls}
                    cycleId={match.cycleId}
                    innings={match.innings}
                  />
                )}
                <InningsInThree
                  matchId={matchId}
                  cycleId={match.cycleId}
                  innings={match.innings}
                />
              </>
            )}

            {activeTab === 'scorecard' && scorecard && (
              <ScorecardPanel scorecard={scorecard} />
            )}

            {activeTab === 'arena' && (
              <>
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
              </>
            )}

            {activeTab === 'chat' && (
              <FanStandChat
                matchId={matchId}
                latestWsMessage={latestChatMessage}
                recentBalls={balls}
                isLiveReconnectTick={status === 'live'}
              />
            )}

            {activeTab === 'ask' && (
              <MatchLensAI
                matchId={matchId}
                innings={match.innings}
                currentSeq={lastAppliedSeq}
              />
            )}
          </div>

          {/* Desktop 12-column broadcast layout */}
          <div className="hidden lg:block space-y-6">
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
                <InningsInThree
                  matchId={matchId}
                  cycleId={match.cycleId}
                  innings={match.innings}
                />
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
          </div>

          {/* Mobile-first fixed bottom navigation bar with safe-area inset */}
          <nav
            aria-label="Match centre sections"
            className="fixed bottom-0 left-0 right-0 z-40 border-t border-[#253340] bg-[#0B1015]/95 backdrop-blur-sm pb-[env(safe-area-inset-bottom)] lg:hidden"
          >
            <div className="grid grid-cols-5">
              {MOBILE_TABS.map((tab) => {
                const isActive = activeTab === tab.id
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-current={isActive ? 'page' : undefined}
                    onClick={() => setActiveTab(tab.id)}
                    className={`min-h-[44px] flex items-center justify-center text-xs font-semibold transition cursor-pointer ${
                      isActive
                        ? 'text-[#B6F34A] border-t-2 border-[#B6F34A]'
                        : 'text-[#94A3B8] border-t-2 border-transparent hover:text-[#F1F5F9]'
                    }`}
                  >
                    {tab.label}
                  </button>
                )
              })}
            </div>
          </nav>
        </>
      )}
    </main>
  )
}
