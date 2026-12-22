import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'
import { ApiError, authApi, getStoredToken, setStoredToken } from '../services/api'
import type { LoginPayload, SignupPayload, User } from '../types/auth'

export interface AuthContextValue {
  user: User | null
  token: string | null
  isLoading: boolean
  sessionMessage: string | null
  clearSessionMessage: () => void
  login: (payload: LoginPayload) => Promise<void>
  signup: (payload: SignupPayload) => Promise<void>
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [token, setToken] = useState<string | null>(() => getStoredToken())
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getStoredToken()))
  const [sessionMessage, setSessionMessage] = useState<string | null>(null)

  const clearSession = useCallback((message?: string) => {
    setStoredToken(null)
    setToken(null)
    setUser(null)
    if (message) {
      setSessionMessage(message)
    }
  }, [])

  // Restore session on initial mount if a token exists in sessionStorage.
  useEffect(() => {
    const existingToken = getStoredToken()
    if (!existingToken) {
      setIsLoading(false)
      return
    }

    let cancelled = false
    authApi
      .me(existingToken)
      .then((profile) => {
        if (!cancelled) {
          setUser(profile)
          setToken(existingToken)
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          if (error instanceof ApiError && error.status === 401) {
            clearSession('Your session has expired. Please sign in again.')
          } else {
            clearSession()
          }
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false)
        }
      })

    return () => {
      cancelled = true
    }
  }, [clearSession])

  const login = useCallback(async (payload: LoginPayload) => {
    const res = await authApi.login(payload)
    setStoredToken(res.token)
    setToken(res.token)
    setUser(res.user)
    setSessionMessage(null)
  }, [])

  const signup = useCallback(async (payload: SignupPayload) => {
    const res = await authApi.signup(payload)
    setStoredToken(res.token)
    setToken(res.token)
    setUser(res.user)
    setSessionMessage(null)
  }, [])

  const logout = useCallback(() => {
    clearSession()
  }, [clearSession])

  const clearSessionMessage = useCallback(() => {
    setSessionMessage(null)
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      isLoading,
      sessionMessage,
      clearSessionMessage,
      login,
      signup,
      logout,
    }),
    [user, token, isLoading, sessionMessage, clearSessionMessage, login, signup, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
