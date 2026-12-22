import { Link } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

const UPCOMING_FEATURES = [
  {
    name: 'Never Miss a Ball',
    phase: 'Phase 4',
    description:
      'Automatic WebSocket reconnect replay that buffers live deliveries, fills every missed sequence in ascending order, and deduplicates before switching back to live mode.',
  },
  {
    name: 'MatchLens AI',
    phase: 'Phase 7',
    description:
      'Grounded match Q&A backed by controlled statistical intents and verified database facts—never invented scores or unrestricted AI queries.',
  },
  {
    name: 'Prediction Arena',
    phase: 'Phase 5',
    description:
      'Cycle-aware over predictions locked atomically before the first delivery, with 10/3/0 scoring, idempotent settlement, and a live leaderboard.',
  },
  {
    name: 'Match Pulse',
    phase: 'Phase 8',
    description:
      'Mobile-first visual match statistics calculated directly from immutable ball-by-ball delivery history stored in MongoDB.',
  },
]

export function LandingPage() {
  const { user } = useAuth()

  return (
    <main className="mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-20">
      {/* Hero */}
      <section className="max-w-3xl">
        <div className="inline-flex items-center gap-2 rounded-full border border-[#24324B] bg-[#151F30] px-3 py-1 text-xs font-semibold tracking-wide text-[#B6F34A]">
          <span className="h-2 w-2 rounded-full bg-[#B6F34A] animate-pulse" aria-hidden="true" />
          PHASE 3 · SIMULATED MATCH ENGINE LIVE
        </div>

        <h1 className="mt-6 text-4xl font-extrabold tracking-tight text-[#F1F5F9] sm:text-6xl leading-[1.08]">
          Krikbuzz Live
          <span className="block text-[#B6F34A] mt-1">Never Miss a Ball.</span>
        </h1>

        <p className="mt-6 text-base sm:text-lg leading-relaxed text-[#94A3B8]">
          A mobile-first, real-time cricket match centre engineered with persistent ball-by-ball
          history, reconnect replay, atomic over predictions, moderated fan chat, and grounded AI
          match intelligence.
        </p>

        <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">
          <Link
            to="/match"
            className="inline-flex items-center justify-center rounded-lg bg-[#B6F34A] px-6 py-3 text-sm font-bold text-[#0B111E] hover:brightness-105 transition"
          >
            Watch Live Simulated Match
          </Link>
          {user ? (
            <Link
              to="/dashboard"
              className="inline-flex items-center justify-center rounded-lg border border-[#24324B] bg-[#151F30] px-6 py-3 text-sm font-semibold text-[#F1F5F9] hover:border-[#B6F34A]/60 transition"
            >
              Open Match Centre
            </Link>
          ) : (
            <Link
              to="/signup"
              className="inline-flex items-center justify-center rounded-lg border border-[#24324B] bg-[#151F30] px-6 py-3 text-sm font-semibold text-[#F1F5F9] hover:border-[#B6F34A]/60 transition"
            >
              Create Fan Account
            </Link>
          )}
        </div>
      </section>

      {/* Current status vs upcoming features */}
      <section className="mt-16 border-t border-[#24324B] pt-12">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="text-xl font-bold tracking-tight text-[#F1F5F9] sm:text-2xl">
              Signature Platform Capabilities
            </h2>
            <p className="mt-1 text-sm text-[#94A3B8]">
              Authentication and role-based access are live now. Match features below are scheduled
              for upcoming phases.
            </p>
          </div>
          <span className="inline-flex w-fit items-center rounded-md border border-[#24324B] bg-[#151F30] px-2.5 py-1 text-xs font-mono text-[#94A3B8]">
            Roadmap Preview
          </span>
        </div>

        <div className="mt-8 grid gap-5 sm:grid-cols-2">
          {UPCOMING_FEATURES.map((feature) => (
            <article
              key={feature.name}
              className="rounded-xl border border-[#24324B] bg-[#151F30] p-6"
            >
              <div className="flex items-center justify-between gap-4">
                <h3 className="text-base font-bold text-[#F1F5F9]">{feature.name}</h3>
                <span className="shrink-0 rounded-md border border-[#24324B] bg-[#0B111E] px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#94A3B8]">
                  Upcoming · {feature.phase}
                </span>
              </div>
              <p className="mt-3 text-sm leading-relaxed text-[#94A3B8]">{feature.description}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Working right now */}
      <section className="mt-12 rounded-xl border border-[#24324B] bg-[#151F30] p-6 sm:p-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-[#B6F34A]">
              Live in Phase 2
            </span>
            <h2 className="mt-1 text-lg font-bold text-[#F1F5F9]">
              Account &amp; Security Foundation
            </h2>
            <p className="mt-1 text-sm text-[#94A3B8]">
              FastAPI + PyMongo Async, Argon2 password hashing, signed JWT authentication, MongoDB
              unique email indexing, and backend-enforced fan/admin authorization.
            </p>
          </div>
          <Link
            to={user ? '/dashboard' : '/signup'}
            className="shrink-0 inline-flex items-center justify-center rounded-lg border border-[#B6F34A]/50 px-4 py-2 text-sm font-semibold text-[#B6F34A] hover:bg-[#B6F34A]/10 transition"
          >
            {user ? 'View Account' : 'Get Started'}
          </Link>
        </div>
      </section>
    </main>
  )
}
