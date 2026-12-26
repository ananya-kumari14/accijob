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

type ViewTab = 'overview' | 'scorecard' | 'community'

const VIEW_TABS: { id: ViewTab; label: string; desc: string }[] = [
  { id: 'overview', label: 'Live & Arena', desc: 'Ball feed, predictions & standings' },
  { id: 'scorecard', label: 'Scorecard & Pulse', desc: 'Batting, bowling & momentum' },
  { id: 'community', label: 'Fan Stand & AI', desc: 'Chat & grounded MatchLens Q&A' },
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
  const [activeTab, setActiveTab] = useState<ViewTab>('overview')

  return (
    <main className="mx-auto max-w-[1400px] px-5 py-8 pb-24 sm:px-8 sm:py-10 lg:px-10 lg:pb-14 space-y-8">
      {loading && !match && <MatchSkeleton />}

      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-[#EF5350]/40 bg-[#EF5350]/10 px-6 py-4 text-sm text-[#F1F5F9]"
        >
          {error}
        </div>
      )}

      {match && (
        <>
          {/* Hero Scoreboard */}
          <LiveScoreboard
            match={match}
            lastUpdatedAt={lastUpdatedAt}
            connectionStatus={status}
            recoveredCount={recoveredCount}
          />

          {/* Compact insight bar */}
          <MatchPulseInsight match={match} scorecard={scorecard} balls={balls} />

          {/* Spacious desktop & tablet section switcher */}
          <div
            role="tablist"
            aria-label="Match centre views"
            className="hidden sm:grid sm:grid-cols-3 gap-3"
          >
            {VIEW_TABS.map((tab) => {
              const isActive = activeTab === tab.id
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  onClick={() => setActiveTab(tab.id)}
                  className={`rounded-2xl border px-5 py-4 text-left transition cursor-pointer ${
                    isActive
                      ? 'border-[#B6F34A]/60 bg-[#141D24] shadow-[0_0_0_1px_rgba(182,243,74,0.2)]'
                      : 'border-[#253340] bg-[#141D24]/50 hover:bg-[#141D24] hover:border-[#334657]'
                  }`}
                >
                  <span
                    className={`block text-sm font-bold ${
                      isActive ? 'text-[#B6F34A]' : 'text-[#F1F5F9]'
                    }`}
                  >
                    {tab.label}
                  </span>
                  <span className="mt-0.5 block text-xs text-[#94A3B8]">{tab.desc}</span>
                </button>
              )
            })}
          </div>

          {/* Spacious Tab Content */}
          {activeTab === 'overview' && (
            <div className="space-y-8">
              <CurrentOverStrip match={match} balls={balls} />

              <div className="grid gap-8 lg:grid-cols-12 items-start">
                <div className="lg:col-span-7 space-y-8">
                  <BallTimeline balls={balls} />
                </div>

                <div className="lg:col-span-5 space-y-8">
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
                </div>
              </div>
            </div>
          )}

          {activeTab === 'scorecard' && (
            <div className="space-y-8">
              <div className="grid gap-8 lg:grid-cols-12 items-start">
                <div className="lg:col-span-7 space-y-8">
                  {scorecard && (
                    <MatchPulse
                      overs={scorecard.overs}
                      balls={balls}
                      cycleId={match.cycleId}
                      innings={match.innings}
                    />
                  )}
                </div>
                <div className="lg:col-span-5 space-y-8">
                  <InningsInThree
                    matchId={matchId}
                    cycleId={match.cycleId}
                    innings={match.innings}
                  />
                </div>
              </div>
              {scorecard && <ScorecardPanel scorecard={scorecard} />}
            </div>
          )}

          {activeTab === 'community' && (
            <div className="grid gap-8 lg:grid-cols-2 items-start">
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
          )}

          {/* Mobile fixed bottom tab bar with safe-area inset */}
          <nav
            aria-label="Match centre sections"
            className="fixed bottom-0 left-0 right-0 z-40 border-t border-[#253340] bg-[#0B1015]/95 backdrop-blur-sm pb-[env(safe-area-inset-bottom)] sm:hidden"
          >
            <div className="grid grid-cols-3">
              {VIEW_TABS.map((tab) => {
                const isActive = activeTab === tab.id
                return (
                  <button
                    key={tab.id}
                    type="button"
                    aria-current={isActive ? 'page' : undefined}
                    onClick={() => setActiveTab(tab.id)}
                    className={`min-h-[48px] flex items-center justify-center text-xs font-semibold transition cursor-pointer ${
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
