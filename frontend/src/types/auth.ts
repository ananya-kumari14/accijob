export type UserRole = 'fan' | 'admin'

export interface User {
  id: string
  email: string
  name: string
  role: UserRole
}

export interface AuthResponse {
  token: string
  user: User
}

export interface SignupPayload {
  email: string
  password: string
  name: string
}

export interface LoginPayload {
  email: string
  password: string
}

export interface ApiErrorDetail {
  field?: string
  message: string
}

export interface ApiErrorPayload {
  error?: {
    code?: string
    message?: string
    details?: ApiErrorDetail[]
  }
}
