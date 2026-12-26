import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ApiError, askApi, type AskResponse } from '../../services/api'

interface MatchLensAIProps {
  matchId: string
  innings: number
  currentSeq: number
}

interface SpeechRecognitionInstance {
  lang: string
  interimResults: boolean
  maxAlternatives: number
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

type SpeechRecognitionCtor = new () => SpeechRecognitionInstance

function getSpeechRecognitionCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export function MatchLensAI({ matchId, innings, currentSeq }: MatchLensAIProps) {
  const [question, setQuestion] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<AskResponse | null>(null)
  const [lastAsked, setLastAsked] = useState('')
  const [showEvidence, setShowEvidence] = useState(false)

  // Phase 9C: Optional browser-native Voice Ask the Match
  const [voiceLang, setVoiceLang] = useState<'en-IN' | 'hi-IN' | 'pa-IN'>('en-IN')
  const [voiceState, setVoiceState] = useState<
    'ready' | 'listening' | 'denied' | 'error'
  >('ready')
  const [speaking, setSpeaking] = useState(false)
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null)
  const speechSupported = getSpeechRecognitionCtor() !== null
  const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop()
        } catch {
          // Ignore stop errors on unmount.
        }
      }
      if (ttsSupported) {
        window.speechSynthesis.cancel()
      }
    }
  }, [ttsSupported])

  const suggestions =
    innings === 2
      ? [
          'How many runs are required?',
          'What is the required run rate?',
          'How many legal deliveries remain?',
        ]
      : [
          'Who is the top scorer?',
          'Which over produced the most runs?',
          'Who has taken the most wickets?',
        ]

  const runQuery = async (q: string) => {
    const trimmed = q.trim()
    if (!trimmed || loading) return
    setLoading(true)
    setError(null)
    setLastAsked(trimmed)
    try {
      const res = await askApi.ask(matchId, trimmed)
      setResult(res)
      setShowEvidence(false)
    } catch (err: unknown) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to query match intelligence right now.',
      )
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    void runQuery(question)
  }

  const toggleListening = () => {
    const Ctor = getSpeechRecognitionCtor()
    if (!Ctor) return

    if (voiceState === 'listening' && recognitionRef.current) {
      recognitionRef.current.stop()
      setVoiceState('ready')
      return
    }

    const rec = new Ctor()
    rec.lang = voiceLang
    rec.interimResults = false
    rec.maxAlternatives = 1

    rec.onresult = (event) => {
      const transcript = event.results?.[0]?.[0]?.transcript?.trim() ?? ''
      if (transcript) {
        // Put transcript in editable input for user review before submitting.
        setQuestion(transcript)
      }
      setVoiceState('ready')
    }
    rec.onerror = (event) => {
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        setVoiceState('denied')
      } else {
        setVoiceState('error')
      }
    }
    rec.onend = () => {
      setVoiceState((prev) => (prev === 'listening' ? 'ready' : prev))
    }

    recognitionRef.current = rec
    setVoiceState('listening')
    rec.start()
  }

  const toggleSpeak = () => {
    if (!ttsSupported || !result) return
    if (speaking) {
      window.speechSynthesis.cancel()
      setSpeaking(false)
      return
    }
    const utter = new SpeechSynthesisUtterance(result.answer)
    utter.lang = voiceLang
    utter.onend = () => setSpeaking(false)
    utter.onerror = () => setSpeaking(false)
    setSpeaking(true)
    window.speechSynthesis.speak(utter)
  }

  const isStale = result !== null && currentSeq > result.asOfSeq

  return (
    <section
      aria-label="MatchLens AI grounded Q&A"
      className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 sm:p-7 space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-[#F1F5F9]">MatchLens AI</h2>
          <p className="text-xs text-[#94A3B8]">
            Grounded answers backed strictly by verified MongoDB match data.
          </p>
        </div>
        <span className="rounded-md border border-[#19C987]/40 bg-[#19C987]/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-[#19C987]">
          Evidence Verified
        </span>
      </div>

      {/* Suggested state-aware questions */}
      <div className="flex flex-wrap gap-1.5">
        {suggestions.map((s) => (
          <button
            key={s}
            type="button"
            disabled={loading}
            onClick={() => {
              setQuestion(s)
              void runQuery(s)
            }}
            className="rounded-full border border-[#253340] bg-[#0B1015] px-2.5 py-1 text-[11px] text-[#94A3B8] hover:border-[#B6F34A]/60 hover:text-[#F1F5F9] disabled:opacity-50 transition cursor-pointer"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Question form with optional voice input */}
      <form onSubmit={handleSubmit} className="space-y-2">
        <div className="flex gap-2">
          <input
            type="text"
            value={question}
            maxLength={300}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about score, top scorer, run rate, overs…"
            aria-label="Ask the match"
            disabled={loading}
            className="flex-1 rounded-lg border border-[#253340] bg-[#0B1015] px-3 py-2 text-xs text-[#F1F5F9] placeholder-[#94A3B8]/60 focus:border-[#B6F34A] focus:outline-none"
          />
          {speechSupported && (
            <button
              type="button"
              onClick={toggleListening}
              aria-label={voiceState === 'listening' ? 'Stop listening' : 'Ask with voice'}
              aria-pressed={voiceState === 'listening'}
              className={`shrink-0 rounded-lg border px-2.5 py-2 text-xs font-semibold transition cursor-pointer ${
                voiceState === 'listening'
                  ? 'border-[#EF5350] bg-[#EF5350]/20 text-[#FCA5A5]'
                  : 'border-[#253340] bg-[#0B1015] text-[#94A3B8] hover:text-[#F1F5F9]'
              }`}
            >
              {voiceState === 'listening' ? 'Stop' : 'Mic'}
            </button>
          )}
          <button
            type="submit"
            disabled={!question.trim() || loading}
            className="shrink-0 rounded-lg bg-[#B6F34A] px-3.5 py-2 text-xs font-bold text-[#0B1015] hover:brightness-105 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer"
          >
            {loading ? '…' : 'Ask'}
          </button>
        </div>

        {speechSupported && (
          <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-[#94A3B8]">
            <label className="flex items-center gap-1.5">
              Voice language:
              <select
                value={voiceLang}
                onChange={(e) => setVoiceLang(e.target.value as 'en-IN' | 'hi-IN' | 'pa-IN')}
                className="rounded border border-[#253340] bg-[#0B1015] px-1.5 py-0.5 text-[10px] text-[#F1F5F9]"
              >
                <option value="en-IN">English (IN)</option>
                <option value="hi-IN">Hindi</option>
                <option value="pa-IN">Punjabi</option>
              </select>
            </label>
            {voiceState === 'listening' && (
              <span className="text-[#EF5350] font-semibold">Listening… review text before sending</span>
            )}
            {voiceState === 'denied' && (
              <span className="text-[#EF5350]">Microphone permission denied.</span>
            )}
            {voiceState === 'error' && (
              <span className="text-[#EABF59]">Voice recognition unavailable. Please type instead.</span>
            )}
          </div>
        )}
      </form>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-[#EF5350]/40 bg-[#EF5350]/10 px-3 py-2 text-xs text-[#FCA5A5]"
        >
          {error}
        </div>
      )}

      {result && (
        <div className="rounded-lg border border-[#253340] bg-[#0B1015] p-3.5 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] font-mono text-[#94A3B8]">
            <span>
              Cycle {result.matchCycle} · Inn {result.innings} · As of seq #{result.asOfSeq}
              {isStale && (
                <span className="ml-1.5 text-[#EABF59]">(Historical snapshot)</span>
              )}
            </span>
            <div className="flex items-center gap-3">
              {ttsSupported && (
                <button
                  type="button"
                  onClick={toggleSpeak}
                  className="text-[#19C987] hover:underline cursor-pointer"
                >
                  {speaking ? 'Stop audio' : 'Read aloud'}
                </button>
              )}
              {isStale && lastAsked && (
                <button
                  type="button"
                  onClick={() => void runQuery(lastAsked)}
                  className="text-[#B6F34A] hover:underline cursor-pointer"
                >
                  Refresh
                </button>
              )}
            </div>
          </div>

          <p className="text-sm leading-relaxed text-[#F1F5F9]">{result.answer}</p>

          {result.evidence.length > 0 && (
            <div>
              <button
                type="button"
                aria-expanded={showEvidence}
                onClick={() => setShowEvidence((v) => !v)}
                className="font-mono text-[11px] font-semibold text-[#B6F34A] hover:underline cursor-pointer"
              >
                {showEvidence ? 'Hide match evidence' : 'View match evidence'}
              </button>
              {showEvidence && (
                <dl className="mt-2 grid grid-cols-2 gap-2 border-t border-[#253340] pt-2 text-xs">
                  {result.evidence.map((ev) => (
                    <div key={ev.label} className="rounded bg-[#141D24] px-2.5 py-1.5">
                      <dt className="text-[10px] text-[#94A3B8]">{ev.label}</dt>
                      <dd className="font-mono font-semibold text-[#F1F5F9]">
                        {String(ev.value)}
                      </dd>
                    </div>
                  ))}
                </dl>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
