export type PredictionBucket = '0-5' | '6-10' | '11+'
export type PredictionStatus = 'pending' | 'settled' | 'void'

export interface PredictionRecord {
  id: string
  userId: string
  matchId: string
  cycleId: number
  innings: number
  over: number
  bucket: PredictionBucket
  status: PredictionStatus
  submittedAtSeq: number
  actualRuns: number | null
  actualBucket: PredictionBucket | null
  points: number
  createdAt: string | null
  settledAt: string | null
}

export interface CommunitySentiment {
  totalVotes: number
  counts: Record<PredictionBucket, number>
  percentages: Record<PredictionBucket, number>
}

export interface PredictionWindowStatus {
  matchId: string
  cycleId: number
  innings: number
  targetOver: number
  overNumberDisplay: number
  overConvention: 'zero_based'
  status: 'open' | 'locked' | 'completed' | 'void'
  sentiment: CommunitySentiment | null
}

export interface LeaderboardEntry {
  rank: number
  userId: string
  name: string
  totalPoints: number
  settledPredictions: number
  correctPredictions: number
  accuracy: number
  streak: number
}

export interface LeaderboardResponse {
  matchId: string
  cycleId: number | null
  scope: 'cycle' | 'all'
  entries: LeaderboardEntry[]
}

export interface MyPredictionsResponse {
  matchId: string
  cycleId: number
  streak: number
  myStanding: LeaderboardEntry | null
  predictions: PredictionRecord[]
}
