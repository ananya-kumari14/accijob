import { useAuth } from '../hooks/useAuth'

const MATCH_CENTRE_SLOTS = [
  {
    title: 'Live Ball-by-Ball Feed',
    phase: 'Phases 3–4',
    detail: 'Persistent simulator deliveries and WebSocket reconnect replay will appear here.',
  },
  {
    title: 'Prediction Arena',
    phase: 'Phase 5',
    detail: 'Over run-bucket predictions and derived leaderboard rankings will be mounted here.',
  },
  {
    title: 'Moderated Fan Chat',
    phase: 'Phase 6',
    detail: 'Rate-limited, AI-moderated live fan commentary will be integrated here.',
  },
  {
    title: 'MatchLens AI & Pulse',
    phase: 'Phases 7–8',
    detail: 'Grounded Q&A with evidence citations and computed delivery analytics will live here.',
  },
]

export function DashboardPage() {
  const { user } = useAuth()

  if (!user) return null

  return (
    <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6 sm:py-12">
      {/* Header */}
      <section className="rounded-2xl border border-[#24324B] bg-[#151F30] p-6 sm:p-8">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-[#B6F34A]">
              Authenticated Session
            </p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#F1F5F9] sm:text-3xl">
              Welcome, {user.name}
            </h1>
            <p className="mt-1.5 text-sm text-[#94A3B8]">
              Your account is verified against MongoDB and authorized for the match centre shell.
            </p>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-[#24324B] bg-[#0B111E] px-4 py-2.5">
            <span className="h-2 w-2 rounded-full bg-[#B6F34A]" aria-hidden="true" />
            <span className="text-xs font-semibold uppercase tracking-wider text-[#F1F5F9]">
              Role: {user.role}
            </span>
          </div>
        </div>

        <dl className="mt-6 grid gap-4 border-t border-[#24324B] pt-6 sm:grid-cols-3">
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-[#94A3B8]">Email</dt>
            <dd className="mt-1 text-sm font-medium text-[#F1F5F9] break-all">{user.email}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-[#94A3B8]">User ID</dt>
            <dd className="mt-1 font-mono text-xs text-[#F1F5F9] break-all">{user.id}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wider text-[#94A3B8]">
              Current Phase
            </dt>
            <dd className="mt-1 text-sm font-medium text-[#F1F5F9]">
              Phase 2 — Foundation &amp; Auth
            </dd>
          </div>
        </dl>
      </section>

      {/* Match Centre Slots */}
      <section className="mt-10">
        <h2 className="text-lg font-bold text-[#F1F5F9]">Match Centre Workspace</h2>
        <p className="mt-1 text-sm text-[#94A3B8]">
          No live match data is simulated in Phase 2. Upcoming modules are reserved below.
        </p>

        <div className="mt-6 grid gap-5 sm:grid-cols-2">
          {MATCH_CENTRE_SLOTS.map((slot) => (
            <article
              key={slot.title}
              className="rounded-xl border border-dashed border-[#24324B] bg-[#151F30]/70 p-6"
            >
              <div className="flex items-center justify-between gap-3">
                <h3 className="text-base font-semibold text-[#F1F5F9]">{slot.title}</h3>
                <span className="shrink-0 rounded-md border border-[#24324B] bg-[#0B111E] px-2 py-0.5 text-[11px] font-mono text-[#94A3B8]">
                  {slot.phase}
                </span>
              </div>
              <p className="mt-2.5 text-sm leading-relaxed text-[#94A3B8]">{slot.detail}</p>
            </article>
          ))}
        </div>
      </section>
    </main>
  )
}
