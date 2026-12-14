import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { authApi, clearAuth, getStoredUser, getToken, setUnauthorizedHandler, saveAuth } from './api'
import type { User } from './types'

interface AuthContextValue {
  user: User | null
  sessionExpired: boolean
  clearSessionExpired: () => void
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName: string, employeeCode?: string) => Promise<void>
  logout: () => void
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(getStoredUser)
  const [sessionExpired, setSessionExpired] = useState(false)

  const handleSessionInvalid = useCallback(() => {
    clearAuth()
    setUser(null)
    setSessionExpired(true)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(handleSessionInvalid)
    return () => setUnauthorizedHandler(null)
  }, [handleSessionInvalid])

  const refreshUser = useCallback(async () => {
    if (!getToken()) return
    try {
      const fresh = await authApi.me()
      localStorage.setItem('accommodation_user', JSON.stringify(fresh))
      setUser(fresh)
    } catch {
      // Handled by 401 unauthorized callback if invalid/inactive
    }
  }, [])

  useEffect(() => {
    if (getToken()) {
      void refreshUser()
    }
  }, [refreshUser])

  const login = async (email: string, password: string) => {
    const response = await authApi.login(email, password)
    saveAuth(response)
    setSessionExpired(false)
    setUser(response.user)
  }

  const register = async (email: string, password: string, fullName: string, employeeCode?: string) => {
    const response = await authApi.register(email, password, fullName, employeeCode)
    saveAuth(response)
    setSessionExpired(false)
    setUser(response.user)
  }

  const logout = () => {
    clearAuth()
    setSessionExpired(false)
    setUser(null)
  }

  const clearSessionExpired = () => setSessionExpired(false)

  return (
    <AuthContext.Provider value={{ user, sessionExpired, clearSessionExpired, login, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within AuthProvider')
  return context
}
