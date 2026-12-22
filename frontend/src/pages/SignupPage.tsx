import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { ApiError } from '../services/api'

export function SignupPage() {
  const { signup } = useAuth()
  const navigate = useNavigate()

  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)

    const trimmedName = name.trim()
    const trimmedEmail = email.trim()

    if (!trimmedName) {
      setError('Please enter your display name.')
      return
    }
    if (!trimmedEmail || !trimmedEmail.includes('@')) {
      setError('Please enter a valid email address.')
      return
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters long.')
      return
    }

    setSubmitting(true)
    try {
      await signup({ name: trimmedName, email: trimmedEmail, password })
      navigate('/dashboard', { replace: true })
    } catch (err: unknown) {
      if (err instanceof ApiError) {
        setError(err.message)
      } else {
        setError('Unable to create your account right now. Please try again.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-md items-center px-4 py-12 sm:px-6">
      <div className="w-full rounded-2xl border border-[#24324B] bg-[#151F30] p-6 sm:p-8">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-[#B6F34A]">
            Join as a Fan
          </p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-[#F1F5F9]">
            Create your account
          </h1>
          <p className="mt-1.5 text-sm text-[#94A3B8]">
            Public registration creates a verified fan profile stored in MongoDB.
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-5 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-4 py-3 text-sm text-[#F1F5F9]"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
          <div>
            <label htmlFor="signup-name" className="block text-sm font-medium text-[#F1F5F9]">
              Display name
            </label>
            <input
              id="signup-name"
              name="name"
              type="text"
              autoComplete="name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Ananya"
              className="mt-1.5 block w-full rounded-lg border border-[#24324B] bg-[#0B111E] px-3.5 py-2.5 text-sm text-[#F1F5F9] placeholder-[#94A3B8]/60 focus:border-[#B6F34A] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="signup-email" className="block text-sm font-medium text-[#F1F5F9]">
              Email address
            </label>
            <input
              id="signup-email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="fan@example.com"
              className="mt-1.5 block w-full rounded-lg border border-[#24324B] bg-[#0B111E] px-3.5 py-2.5 text-sm text-[#F1F5F9] placeholder-[#94A3B8]/60 focus:border-[#B6F34A] focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="signup-password" className="block text-sm font-medium text-[#F1F5F9]">
              Password
            </label>
            <input
              id="signup-password"
              name="password"
              type="password"
              autoComplete="new-password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              className="mt-1.5 block w-full rounded-lg border border-[#24324B] bg-[#0B111E] px-3.5 py-2.5 text-sm text-[#F1F5F9] placeholder-[#94A3B8]/60 focus:border-[#B6F34A] focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="mt-2 w-full rounded-lg bg-[#B6F34A] px-4 py-2.5 text-sm font-bold text-[#0B111E] hover:brightness-105 disabled:opacity-60 disabled:cursor-not-allowed transition cursor-pointer"
          >
            {submitting ? 'Creating account…' : 'Create Account'}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-[#94A3B8]">
          Already registered?{' '}
          <Link to="/login" className="font-semibold text-[#B6F34A] hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  )
}
