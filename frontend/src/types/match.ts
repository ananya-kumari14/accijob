export interface TeamRef {
  id: string
  name: string
  shortName: string
}

export interface MatchScore {
  runs: number
  wickets: number
  overs: string
  legalBalls: number
  runRate: number
}

export interface ChaseInfo {
  target: number
  remainingRuns: number
  remainingBalls: number
  requiredRunRate: number
}

export interface BatterSummary {
  id: string
  name: string
  shortName: string
  runs: number
  balls: number
  fours: number
  sixes: number
  strikeRate: number
  isOut: boolean
  dismissal: string | null
  isStriker?: boolean
  isNonStriker?: boolean
}

export interface BowlerSummary {
  id: string
  name: string
  shortName: string
  legalBalls: number
  overs: string
  runsConceded: number
  wickets: number
  economy: number
  isCurrentBowler?: boolean
}

export interface LastResult {
  cycleId: number
  winner: string
  summary: string
  endedAtSeq: number
  completedAt: string | null
  innings1?: { battingTeam: string; runs: number; wickets: number; overs: string } | null
  innings2?: { battingTeam: string; runs: number; wickets: number; overs: string } | null
}

export interface MatchSummary {
  id: string
  cycleId: number
  status: string
  isSimulated: boolean
  teamA: TeamRef
  teamB: TeamRef
  battingTeam: string
  bowlingTeam: string
  innings: number
  maxOvers: number
  isFreeHit: boolean
  score: MatchScore
  lastSeq: number
  striker: BatterSummary
  nonStriker: BatterSummary
  bowler: BowlerSummary
  target?: number
  chase?: ChaseInfo
  lastResult: LastResult | null
  updatedAt: string | null
}

export interface ScoreAfter {
  cycleId: number
  innings: number
  battingTeam: string
  bowlingTeam: string
  runs: number
  wickets: number
  legalBalls: number
  overs: string
  runRate: number
  target: number | null
}

export interface BallEvent {
  id: string
  matchId: string
  cycleId: number
  seq: number
  innings: number
  over: number
  legalBallsBefore: number
  batterId: string
  bowlerId: string
  runsOffBat: number
  extraRuns: number
  extraType: 'wide' | 'noball' | 'bye' | 'legbye' | null
  totalRuns: number
  isLegal: boolean
  isWicket: boolean
  dismissalType: string | null
  dismissedPlayerId: string | null
  scoreAfter: ScoreAfter
  commentary: string
  commentaryStatus: string
  createdAt: string | null
}

export interface OverRecord {
  matchId: string
  cycleId: number
  innings: number
  over: number
  status: 'open' | 'locked' | 'completed' | 'void'
  legalBalls: number
  totalRuns: number
  firstSeq: number | null
  lastSeq: number | null
  version: number
  settledAt: string | null
}

export interface ExtrasBreakdown {
  wides: number
  noBalls: number
  byes: number
  legByes: number
  total: number
}

export interface InningsScoreRow {
  innings: number
  battingTeam: string
  runs: number
  wickets: number
  overs: string
  legalBalls: number
  runRate: number
  extras: ExtrasBreakdown
}

export interface MatchScorecard {
  matchId: string
  cycleId: number
  isSimulated: boolean
  status: string
  innings: number
  maxOvers: number
  teamA: TeamRef
  teamB: TeamRef
  battingTeam: string
  bowlingTeam: string
  inningsScores: InningsScoreRow[]
  batting: BatterSummary[]
  bowling: BowlerSummary[]
  extras: ExtrasBreakdown
  partnership: { runs: number; legalBalls: number }
  chase: ChaseInfo | null
  overs: OverRecord[]
  lastResult: LastResult | null
  lastSeq: number
  updatedAt: string | null
  players: Record<string, { id: string; name: string; shortName: string }>
}
