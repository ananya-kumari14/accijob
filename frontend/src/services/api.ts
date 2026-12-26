import type {
  ApiErrorPayload,
  AuthResponse,
  LoginPayload,
  SignupPayload,
  User,
} from '../types/auth'
import type { BallEvent, MatchScorecard, MatchSummary } from '../types/match'
import type { ChatHistoryResponse, ChatMessage } from '../types/chat'
import type {
  LeaderboardResponse,
  MyPredictionsResponse,
  PredictionBucket,
  PredictionRecord,
  PredictionWindowStatus,
} from '../types/prediction'

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
).replace(/\/$/, '')

const TOKEN_STORAGE_KEY = 'krikbuzz_auth_token'

export class ApiError extends Error {
  status: number
  code?: string

  constructor(message: string, status: number, code?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export function getStoredToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token)
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY)
    }
  } catch {
    // Ignore storage access errors in restricted browsing contexts.
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers)
  if (options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`)
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    })
  } catch {
    throw new ApiError(
      'Unable to reach the server. Please check your connection and try again.',
      0,
      'NETWORK_ERROR',
    )
  }

  let data: unknown = null
  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.includes('application/json')) {
    data = await response.json().catch(() => null)
  }

  if (!response.ok) {
    const payload = (data ?? {}) as ApiErrorPayload
    const message =
      payload.error?.message ||
      (response.status === 401
        ? 'Your session is invalid or has expired.'
        : 'Request failed. Please try again.')
    throw new ApiError(message, response.status, payload.error?.code)
  }

  return data as T
}

export const authApi = {
  signup(payload: SignupPayload): Promise<AuthResponse> {
    return request<AuthResponse>('/api/auth/signup', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  login(payload: LoginPayload): Promise<AuthResponse> {
    return request<AuthResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  me(token: string): Promise<User> {
    return request<User>('/api/auth/me', { method: 'GET' }, token)
  },

  health(): Promise<{ status: string }> {
    return request<{ status: string }>('/api/health', { method: 'GET' })
  },
}

export const matchApi = {
  listMatches(signal?: AbortSignal): Promise<{ matches: MatchSummary[] }> {
    return request<{ matches: MatchSummary[] }>('/api/matches', { method: 'GET', signal })
  },

  getBallsSince(
    matchId: string,
    sinceSeq: number,
    signal?: AbortSignal,
  ): Promise<{ balls: BallEvent[] }> {
    const safeSince = Math.max(0, Math.floor(sinceSeq))
    return request<{ balls: BallEvent[] }>(
      `/api/matches/${encodeURIComponent(matchId)}/balls?since=${safeSince}`,
      { method: 'GET', signal },
    )
  },

  getScorecard(matchId: string, signal?: AbortSignal): Promise<MatchScorecard> {
    return request<MatchScorecard>(
      `/api/matches/${encodeURIComponent(matchId)}/scorecard`,
      { method: 'GET', signal },
    )
  },
}

export const predictionApi = {
  getStatus(matchId: string, signal?: AbortSignal): Promise<PredictionWindowStatus> {
    return request<PredictionWindowStatus>(
      `/api/matches/${encodeURIComponent(matchId)}/predictions/status`,
      { method: 'GET', signal },
    )
  },

  submit(
    matchId: string,
    payload: { innings: number; over: number; bucket: PredictionBucket },
    token: string,
  ): Promise<{ prediction: PredictionRecord }> {
    return request<{ prediction: PredictionRecord }>(
      `/api/matches/${encodeURIComponent(matchId)}/predictions`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    )
  },

  getMine(
    matchId: string,
    token: string,
    signal?: AbortSignal,
  ): Promise<MyPredictionsResponse> {
    return request<MyPredictionsResponse>(
      `/api/matches/${encodeURIComponent(matchId)}/predictions/me`,
      { method: 'GET', signal },
      token,
    )
  },

  getLeaderboard(
    matchId: string,
    scope: 'cycle' | 'all' = 'cycle',
    signal?: AbortSignal,
  ): Promise<LeaderboardResponse> {
    return request<LeaderboardResponse>(
      `/api/matches/${encodeURIComponent(matchId)}/leaderboard?scope=${scope}`,
      { method: 'GET', signal },
    )
  },
}

export const chatApi = {
  getHistory(
    matchId: string,
    limit = 50,
    before?: string,
    signal?: AbortSignal,
  ): Promise<ChatHistoryResponse> {
    const params = new URLSearchParams({ limit: String(limit) })
    if (before) params.set('before', before)
    return request<ChatHistoryResponse>(
      `/api/matches/${encodeURIComponent(matchId)}/chat?${params.toString()}`,
      { method: 'GET', signal },
    )
  },

  send(
    matchId: string,
    payload: { text: string; ballSeq?: number; idempotencyKey?: string },
    token: string,
  ): Promise<{ message: ChatMessage }> {
    return request<{ message: ChatMessage }>(
      `/api/matches/${encodeURIComponent(matchId)}/chat`,
      { method: 'POST', body: JSON.stringify(payload) },
      token,
    )
  },
}

export interface AskEvidenceItem {
  label: string
  value: string | number
}

export interface AskResponse {
  answer: string
  status: 'answered' | 'unsupported' | 'clarification_needed'
  intent: string
  matchCycle: number
  innings: number
  asOfSeq: number
  evidence: AskEvidenceItem[]
}

export const askApi = {
  ask(matchId: string, question: string): Promise<AskResponse> {
    return request<AskResponse>(
      `/api/matches/${encodeURIComponent(matchId)}/ask`,
      { method: 'POST', body: JSON.stringify({ question }) },
    )
  },
}
