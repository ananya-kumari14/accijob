import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { Logo } from './Logo'

export function Navbar() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)

  const handleLogout = () => {
    logout()
    setMenuOpen(false)
    navigate('/')
  }

  return (
    <header className="sticky top-0 z-40 border-b border-[#24324B] bg-[#0B111E]/95 backdrop-blur-sm">
      <div className="mx-auto flex h-16 max-w-[1400px] items-center justify-between px-5 sm:px-8 lg:px-10">
        <Logo />

        {/* Desktop nav */}
        <nav aria-label="Primary navigation" className="hidden items-center gap-6 sm:flex">
          <Link
            to="/match"
            className="text-sm font-medium text-[#94A3B8] hover:text-[#B6F34A] transition-colors"
          >
            Live Match
          </Link>
          {user ? (
            <>
              <Link
                to="/dashboard"
                className="text-sm font-medium text-[#94A3B8] hover:text-[#F1F5F9] transition-colors"
              >
                Dashboard
              </Link>
              <div className="flex items-center gap-3 pl-3 border-l border-[#24324B]">
                <span className="text-sm font-medium text-[#F1F5F9]">{user.name}</span>
                <span className="rounded-md border border-[#24324B] bg-[#151F30] px-2 py-0.5 text-xs font-semibold uppercase tracking-wider text-[#B6F34A]">
                  {user.role}
                </span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="rounded-lg border border-[#24324B] px-3 py-1.5 text-sm font-medium text-[#94A3B8] hover:border-[#EF4444]/60 hover:text-[#F1F5F9] transition-colors cursor-pointer"
                >
                  Log out
                </button>
              </div>
            </>
          ) : (
            <>
              <Link
                to="/login"
                className="text-sm font-medium text-[#94A3B8] hover:text-[#F1F5F9] transition-colors"
              >
                Log in
              </Link>
              <Link
                to="/signup"
                className="rounded-lg bg-[#B6F34A] px-4 py-2 text-sm font-bold text-[#0B111E] hover:brightness-105 transition"
              >
                Create Account
              </Link>
            </>
          )}
        </nav>

        {/* Mobile menu toggle */}
        <button
          type="button"
          className="inline-flex h-10 w-10 items-center justify-center rounded-lg border border-[#24324B] text-[#F1F5F9] sm:hidden cursor-pointer"
          aria-label="Toggle navigation menu"
          aria-expanded={menuOpen}
          onClick={() => setMenuOpen((prev) => !prev)}
        >
          <span className="sr-only">Menu</span>
          <svg
            className="h-5 w-5"
            fill="none"
            stroke="currentColor"
            strokeWidth={2}
            viewBox="0 0 24 24"
          >
            {menuOpen ? (
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            ) : (
              <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
            )}
          </svg>
        </button>
      </div>

      {/* Mobile drawer */}
      {menuOpen && (
        <nav
          aria-label="Mobile navigation"
          className="border-t border-[#24324B] bg-[#151F30] px-4 py-4 sm:hidden"
        >
          <div className="flex flex-col gap-3">
            <Link
              to="/match"
              onClick={() => setMenuOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-[#B6F34A] hover:bg-[#1C2940]"
            >
              Live Match
            </Link>
            {user ? (
              <>
                <div className="flex items-center justify-between pb-3 border-b border-[#24324B]">
                  <div>
                    <p className="text-sm font-semibold text-[#F1F5F9]">{user.name}</p>
                    <p className="text-xs text-[#94A3B8]">{user.email}</p>
                  </div>
                  <span className="rounded-md border border-[#24324B] bg-[#0B111E] px-2 py-0.5 text-xs font-semibold uppercase tracking-wider text-[#B6F34A]">
                    {user.role}
                  </span>
                </div>
                <Link
                  to="/dashboard"
                  onClick={() => setMenuOpen(false)}
                  className="rounded-lg px-3 py-2 text-sm font-medium text-[#F1F5F9] hover:bg-[#1C2940]"
                >
                  Dashboard
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="rounded-lg border border-[#24324B] px-3 py-2 text-left text-sm font-medium text-[#F1F5F9] hover:border-[#EF4444]/60 cursor-pointer"
                >
                  Log out
                </button>
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  onClick={() => setMenuOpen(false)}
                  className="rounded-lg px-3 py-2 text-sm font-medium text-[#F1F5F9] hover:bg-[#1C2940]"
                >
                  Log in
                </Link>
                <Link
                  to="/signup"
                  onClick={() => setMenuOpen(false)}
                  className="rounded-lg bg-[#B6F34A] px-3 py-2 text-center text-sm font-bold text-[#0B111E]"
                >
                  Create Account
                </Link>
              </>
            )}
          </div>
        </nav>
      )}
    </header>
  )
}
