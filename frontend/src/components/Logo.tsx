import { Link } from 'react-router-dom'

export function Logo({ className = '' }: { className?: string }) {
  return (
    <Link
      to="/"
      className={`inline-flex items-center gap-2.5 font-extrabold tracking-tight text-[#F1F5F9] hover:opacity-90 transition-opacity ${className}`}
    >
      <span
        className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-[#B6F34A] text-[#0B111E] text-sm font-black"
        aria-hidden="true"
      >
        KL
      </span>
      <span className="text-lg">
        Krikbuzz <span className="text-[#B6F34A]">Live</span>
      </span>
    </Link>
  )
}
