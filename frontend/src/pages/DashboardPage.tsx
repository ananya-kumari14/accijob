import { useAuth } from '../hooks/useAuth'
import { MatchCentrePage } from './MatchCentrePage'

export function DashboardPage() {
  const { user } = useAuth()

  if (!user) return null

  return (
    <div className="mx-auto max-w-6xl px-4 pt-6 sm:px-6">
      <section className="rounded-xl border border-[#24324B] bg-[#151F30] px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[#B6F34A]">
            Signed in as {user.role}
          </p>
          <p className="text-sm font-medium text-[#F1F5F9]">
            {user.name} <span className="text-[#94A3B8]">· {user.email}</span>
          </p>
        </div>
        <span className="rounded-md border border-[#24324B] bg-[#0B111E] px-2.5 py-1 font-mono text-[11px] text-[#94A3B8]">
          ID: {user.id}
        </span>
      </section>
      <MatchCentrePage matchId="demo" />
    </div>
  )
}
