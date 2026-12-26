import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../../hooks/useAuth'
import { ApiError, chatApi } from '../../services/api'
import type { ChatMessage } from '../../types/chat'
import type { BallEvent } from '../../types/match'

const MAX_LEN = 280
const QUICK_REACTIONS = [
  'What a shot!',
  'Brilliant bowling!',
  'Incredible catch!',
  'Come on, team!',
]

interface FanStandChatProps {
  matchId: string
  latestWsMessage: ChatMessage | null
  recentBalls: BallEvent[]
  isLiveReconnectTick: boolean
}

export function FanStandChat({
  matchId,
  latestWsMessage,
  recentBalls,
  isLiveReconnectTick,
}: FanStandChatProps) {
  const { user, token } = useAuth()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [loading, setLoading] = useState(true)
  const [draft, setDraft] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [feedback, setFeedback] = useState<{ kind: 'error' | 'info'; text: string } | null>(null)
  const [cooldown, setCooldown] = useState(0)
  const [attachLatestBall, setAttachLatestBall] = useState(false)
  const [hasUnreadBelow, setHasUnreadBelow] = useState(false)

  const listRef = useRef<HTMLDivElement | null>(null)
  const isNearBottomRef = useRef(true)

  const mergeMessages = useCallback((incoming: ChatMessage[]) => {
    setMessages((prev) => {
      const seen = new Set(prev.map((m) => m.id))
      const merged = [...prev]
      for (const m of incoming) {
        if (!seen.has(m.id)) {
          merged.push(m)
          seen.add(m.id)
        }
      }
      merged.sort((a, b) => {
        if (a.createdAt !== b.createdAt) return a.createdAt < b.createdAt ? -1 : 1
        return a.id < b.id ? -1 : 1
      })
      return merged.length > 150 ? merged.slice(merged.length - 150) : merged
    })
  }, [])

  const fetchHistory = useCallback(async () => {
    try {
      const res = await chatApi.getHistory(matchId, 50)
      mergeMessages(res.messages)
    } catch {
      // Keep last known messages on transient error.
    } finally {
      setLoading(false)
    }
  }, [matchId, mergeMessages])

  useEffect(() => {
    void fetchHistory()
  }, [fetchHistory, isLiveReconnectTick])

  useEffect(() => {
    if (!latestWsMessage || latestWsMessage.matchId !== matchId) return
    mergeMessages([latestWsMessage])
    if (!isNearBottomRef.current) {
      setHasUnreadBelow(true)
    }
  }, [latestWsMessage, matchId, mergeMessages])

  // Smart auto-scroll when user is near the bottom.
  useEffect(() => {
    const el = listRef.current
    if (!el) return
    if (isNearBottomRef.current) {
      el.scrollTop = el.scrollHeight
      setHasUnreadBelow(false)
    }
  }, [messages])

  // Rate-limit countdown timer.
  useEffect(() => {
    if (cooldown <= 0) return
    const timer = window.setInterval(() => {
      setCooldown((prev) => (prev <= 1 ? 0 : prev - 1))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [cooldown])

  const handleScroll = () => {
    const el = listRef.current
    if (!el) return
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight
    const near = distance < 48
    isNearBottomRef.current = near
    if (near) setHasUnreadBelow(false)
  }

  const scrollToBottom = () => {
    const el = listRef.current
    if (!el) return
    el.scrollTop = el.scrollHeight
    isNearBottomRef.current = true
    setHasUnreadBelow(false)
  }

  const sendMessage = async (textToSend: string) => {
    const trimmed = textToSend.trim()
    if (!token || !trimmed || submitting || cooldown > 0) return

    setSubmitting(true)
    setFeedback(null)

    const latestBall = recentBalls.length > 0 ? recentBalls[recentBalls.length - 1] : null
    const payload: { text: string; ballSeq?: number } = { text: trimmed }
    if (attachLatestBall && latestBall) {
      payload.ballSeq = latestBall.seq
    }

    try {
      const res = await chatApi.send(matchId, payload, token)
      mergeMessages([res.message])
      setDraft('')
      setAttachLatestBall(false)
      isNearBottomRef.current = true
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        if (err.status === 429) {
          const matchSeconds = err.message.match(/(\d+)/)
          setCooldown(matchSeconds ? Number(matchSeconds[1]) : 3)
          setFeedback({ kind: 'info', text: err.message })
        } else {
          // Preserve draft on 422 moderation rejection or 503 outage!
          setFeedback({ kind: 'error', text: err.message })
        }
      } else {
        setFeedback({ kind: 'error', text: 'Unable to send message right now.' })
      }
    } finally {
      setSubmitting(false)
    }
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    void sendMessage(draft)
  }

  const latestBall = recentBalls.length > 0 ? recentBalls[recentBalls.length - 1] : null

  return (
    <section
      aria-label="The Fan Stand chat"
      className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 sm:p-7 flex flex-col gap-4"
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-[#F1F5F9]">The Fan Stand</h2>
          <p className="text-[11px] text-[#94A3B8]">
            AI-moderated · max 5 messages / 10s
          </p>
        </div>
        <span className="rounded-md border border-[#24324B] bg-[#0B111E] px-2 py-0.5 font-mono text-[10px] text-[#94A3B8]">
          {messages.length} msgs
        </span>
      </div>

      {/* Messages area */}
      <div className="relative">
        <div
          ref={listRef}
          onScroll={handleScroll}
          className="h-80 overflow-y-auto rounded-xl border border-[#253340] bg-[#0B1015] p-4 space-y-3.5"
        >
          {loading ? (
            <p className="text-xs text-[#94A3B8]">Loading fan messages…</p>
          ) : messages.length === 0 ? (
            <p className="text-xs text-[#94A3B8]">
              No messages yet. Share your take on the match!
            </p>
          ) : (
            messages.map((msg) => (
              <article key={msg.id} className="space-y-0.5 text-xs">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-[#B6F34A]">{msg.user.name}</span>
                  {msg.ballContext && (
                    <span className="rounded border border-[#24324B] bg-[#151F30] px-1.5 py-0 font-mono text-[10px] text-[#94A3B8]">
                      {msg.ballContext.overLabel} · {msg.ballContext.label}
                    </span>
                  )}
                  <time className="ml-auto font-mono text-[10px] text-[#94A3B8]">
                    {new Date(msg.createdAt).toLocaleTimeString([], {
                      hour: '2-digit',
                      minute: '2-digit',
                    })}
                  </time>
                </div>
                {/* Plain text rendering ONLY (prevents XSS). */}
                <p className="text-[#F1F5F9] break-words leading-snug">{msg.text}</p>
              </article>
            ))
          )}
        </div>

        {hasUnreadBelow && (
          <button
            type="button"
            onClick={scrollToBottom}
            className="absolute bottom-2 right-3 rounded-full bg-[#B6F34A] px-2.5 py-1 text-[10px] font-bold text-[#0B111E] shadow cursor-pointer"
          >
            New messages ↓
          </button>
        )}
      </div>

      {/* Feedback */}
      {feedback && (
        <div
          role="status"
          aria-live="polite"
          className={`rounded-lg border px-3 py-2 text-xs ${
            feedback.kind === 'error'
              ? 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#FCA5A5]'
              : 'border-amber-400/40 bg-amber-500/10 text-amber-200'
          }`}
        >
          {feedback.text}
        </div>
      )}

      {/* Composer */}
      {!user ? (
        <p className="text-xs text-[#94A3B8]">
          <Link to="/login" className="font-semibold text-[#B6F34A] hover:underline">
            Sign in
          </Link>{' '}
          to join The Fan Stand.
        </p>
      ) : (
        <div className="space-y-2.5">
          {/* Quick reactions reuse the exact moderated submission pipeline */}
          <div className="flex flex-wrap gap-1.5">
            {QUICK_REACTIONS.map((phrase) => (
              <button
                key={phrase}
                type="button"
                disabled={submitting || cooldown > 0}
                onClick={() => void sendMessage(phrase)}
                className="rounded-full border border-[#24324B] bg-[#0B111E] px-2.5 py-1 text-[11px] text-[#94A3B8] hover:border-[#B6F34A]/60 hover:text-[#F1F5F9] disabled:opacity-50 transition cursor-pointer"
              >
                {phrase}
              </button>
            ))}
          </div>

          {latestBall && (
            <label className="flex items-center gap-2 text-[11px] text-[#94A3B8] cursor-pointer">
              <input
                type="checkbox"
                checked={attachLatestBall}
                onChange={(e) => setAttachLatestBall(e.target.checked)}
                className="accent-[#B6F34A]"
              />
              Tag latest delivery (#{latestBall.seq})
            </label>
          )}

          <form onSubmit={handleSubmit} className="flex gap-2">
            <div className="relative flex-1">
              <input
                type="text"
                value={draft}
                maxLength={MAX_LEN}
                onChange={(e) => setDraft(e.target.value)}
                placeholder="Talk cricket with fellow fans…"
                aria-label="Chat message"
                disabled={submitting}
                className="w-full rounded-lg border border-[#24324B] bg-[#0B111E] px-3 py-2 pr-12 text-xs text-[#F1F5F9] placeholder-[#94A3B8]/60 focus:border-[#B6F34A] focus:outline-none"
              />
              <span className="absolute right-2.5 top-1/2 -translate-y-1/2 font-mono text-[10px] text-[#94A3B8]">
                {draft.length}/{MAX_LEN}
              </span>
            </div>
            <button
              type="submit"
              disabled={!draft.trim() || submitting || cooldown > 0}
              className="shrink-0 rounded-lg bg-[#B6F34A] px-3.5 py-2 text-xs font-bold text-[#0B111E] hover:brightness-105 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer"
            >
              {cooldown > 0 ? `${cooldown}s` : submitting ? '…' : 'Send'}
            </button>
          </form>
        </div>
      )}
    </section>
  )
}
