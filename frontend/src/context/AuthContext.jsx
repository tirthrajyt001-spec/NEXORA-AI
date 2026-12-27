import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, getStoredToken, setStoredToken, setUnauthorizedHandler } from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const clearSession = useCallback(() => {
    setStoredToken(null)
    setUser(null)
  }, [])

  const logout = useCallback(() => {
    const token = getStoredToken()
    if (token) {
      // Best-effort server-side JWT revocation; clear localStorage regardless.
      api.logout().catch(() => {})
    }
    clearSession()
  }, [clearSession])

  useEffect(() => {
    setUnauthorizedHandler(clearSession)
    return () => setUnauthorizedHandler(null)
  }, [clearSession])

  useEffect(() => {
    let active = true
    async function hydrate() {
      const token = getStoredToken()
      if (!token) {
        if (active) setLoading(false)
        return
      }
      try {
        const profile = await api.me()
        if (active) setUser(profile)
      } catch {
        setStoredToken(null)
        if (active) setUser(null)
      } finally {
        if (active) setLoading(false)
      }
    }
    hydrate()
    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (email, password) => {
    const res = await api.login({ email, password })
    setStoredToken(res.access_token)
    setUser(res.user)
    return res.user
  }, [])

  const register = useCallback(async (full_name, email, password) => {
    const res = await api.register({ full_name, email, password })
    setStoredToken(res.access_token)
    setUser(res.user)
    return res.user
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        isAuthenticated: Boolean(user),
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
