export function MatchSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading live match" className="space-y-5">
      <div className="rounded-2xl border border-[#253340] bg-[#141D24] p-6 space-y-5 animate-pulse">
        <div className="flex justify-between">
          <div className="h-5 w-36 rounded-full bg-[#253340]" />
          <div className="h-5 w-24 rounded-full bg-[#253340]" />
        </div>
        <div className="space-y-2">
          <div className="h-3.5 w-48 rounded bg-[#253340]" />
          <div className="h-12 w-56 rounded bg-[#253340]" />
        </div>
        <div className="grid gap-3 sm:grid-cols-3 pt-3 border-t border-[#253340]">
          <div className="h-14 rounded-lg bg-[#0B1015]" />
          <div className="h-14 rounded-lg bg-[#0B1015]" />
          <div className="h-14 rounded-lg bg-[#0B1015]" />
        </div>
      </div>
      <div className="h-20 rounded-xl border border-[#253340] bg-[#141D24] animate-pulse" />
      <div className="grid gap-6 lg:grid-cols-12">
        <div className="h-64 rounded-xl border border-[#253340] bg-[#141D24] lg:col-span-7 animate-pulse" />
        <div className="h-64 rounded-xl border border-[#253340] bg-[#141D24] lg:col-span-5 animate-pulse" />
      </div>
    </div>
  )
}
