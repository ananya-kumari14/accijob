import { Navigate, useLocation } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, isLoading } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center px-4">
        <div className="flex items-center gap-3 rounded-xl border border-[#24324B] bg-[#151F30] px-5 py-4 text-sm text-[#94A3B8]">
          <span className="h-2.5 w-2.5 rounded-full bg-[#B6F34A] animate-pulse" aria-hidden="true" />
          Restoring your session…
        </div>
      </div>
    )
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }

  return <>{children}</>
}
