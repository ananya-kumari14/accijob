export interface ChatBallContext {
  seq: number
  innings: number
  overLabel: string
  label: string
}

export interface ChatMessage {
  id: string
  matchId: string
  cycleId: number
  user: {
    id: string
    name: string
  }
  text: string
  ballContext?: ChatBallContext | null
  createdAt: string
}

export interface ChatHistoryResponse {
  messages: ChatMessage[]
  nextCursor: string | null
}
