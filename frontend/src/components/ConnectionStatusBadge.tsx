import type { ConnectionStatus } from '../hooks/useMatchWebSocket'

interface ConnectionStatusBadgeProps {
  status: ConnectionStatus
  recoveredCount: number | null
}

const STATUS_CONFIG: Record<
  ConnectionStatus,
  { label: string; dotClass: string; badgeClass: string; note?: string }
> = {
  live: {
    label: 'Live',
    dotClass: 'bg-[#B6F34A] animate-pulse',
    badgeClass: 'border-[#B6F34A]/40 bg-[#B6F34A]/10 text-[#B6F34A]',
  },
  connecting: {
    label: 'Connecting…',
    dotClass: 'bg-sky-400 animate-pulse',
    badgeClass: 'border-sky-400/40 bg-sky-500/10 text-sky-300',
  },
  reconnecting: {
    label: 'Reconnecting…',
    dotClass: 'bg-amber-400 animate-pulse',
    badgeClass: 'border-amber-400/40 bg-amber-500/10 text-amber-300',
    note: 'Showing last received score',
  },
  catching_up: {
    label: 'Catching up…',
    dotClass: 'bg-sky-400 animate-pulse',
    badgeClass: 'border-sky-400/40 bg-sky-500/10 text-sky-300',
    note: 'Syncing missed deliveries',
  },
  offline: {
    label: 'Offline',
    dotClass: 'bg-[#94A3B8]',
    badgeClass: 'border-[#24324B] bg-[#0B111E] text-[#94A3B8]',
    note: 'Score may be outdated',
  },
  unavailable: {
    label: 'Connection unavailable',
    dotClass: 'bg-[#EF4444]',
    badgeClass: 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#FCA5A5]',
    note: 'Score may be outdated',
  },
}

export function ConnectionStatusBadge({
  status,
  recoveredCount,
}: ConnectionStatusBadgeProps) {
  const cfg = STATUS_CONFIG[status]
  const showRecovered = status === 'live' && recoveredCount !== null && recoveredCount > 0

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex flex-wrap items-center gap-2"
    >
      <span
        className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${cfg.badgeClass}`}
      >
        <span className={`h-1.5 w-1.5 rounded-full ${cfg.dotClass}`} aria-hidden="true" />
        {showRecovered
          ? `Back live · ${recoveredCount} ${recoveredCount === 1 ? 'delivery' : 'deliveries'} recovered`
          : cfg.label}
      </span>
      {!showRecovered && cfg.note && (
        <span className="text-[11px] text-[#94A3B8]">{cfg.note}</span>
      )}
    </div>
  )
}
