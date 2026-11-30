/**
 * Sign-in state.
 * - Access token (15 min) is kept in memory only.
 * - Refresh token is kept in this browser's localStorage so people stay signed in. It rotates
 *   on every use and is revoked on sign-out. (Trade-off: a script injected into the page could
 *   read it; the app sets no third-party scripts and React escapes all content.)
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ApiError, apiFetch } from './api'

export type Role = 'user' | 'moderator' | 'admin'

export interface User {
  id: string
  email: string
  display_name: string
  role: Role
  created_at: string
}

interface Tokens {
  access: string
  refresh: string
}

interface AuthState {
  user: User | null
  ready: boolean
  login: (email: string, password: string) => Promise<User>
  register: (input: { email: string; password: string; display_name?: string }) => Promise<User>
  logout: () => Promise<void>
  /** apiFetch with the access token, refreshing it once if it has expired. */
  authFetch: <T>(path: string, opts?: Parameters<typeof apiFetch>[1]) => Promise<T>
}

const REFRESH_KEY = 'wrf.refresh'
const AuthContext = createContext<AuthState | null>(null)

function readRefresh() {
  try {
    return localStorage.getItem(REFRESH_KEY)
  } catch {
    return null
  }
}
function writeRefresh(token: string | null) {
  try {
    if (token) localStorage.setItem(REFRESH_KEY, token)
    else localStorage.removeItem(REFRESH_KEY)
  } catch {
    /* storage unavailable: session lasts until the tab closes */
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(false)
  const access = useRef<string | null>(null)
  const refreshing = useRef<Promise<string | null> | null>(null)

  const refresh = useCallback(async (): Promise<string | null> => {
    if (refreshing.current) return refreshing.current
    const token = readRefresh()
    if (!token) return null
    refreshing.current = apiFetch<Tokens>('/auth/refresh/', { method: 'POST', body: { refresh: token } })
      .then((t) => {
        access.current = t.access
        writeRefresh(t.refresh)
        return t.access
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) writeRefresh(null)
        access.current = null
        return null
      })
      .finally(() => {
        refreshing.current = null
      })
    return refreshing.current
  }, [])

  const authFetch = useCallback(async <T,>(path: string, opts: Parameters<typeof apiFetch>[1] = {}): Promise<T> => {
    const token = access.current ?? (await refresh())
    try {
      return await apiFetch<T>(path, { ...opts, token })
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && token) {
        const fresh = await refresh()
        if (fresh) return apiFetch<T>(path, { ...opts, token: fresh })
        setUser(null)
      }
      throw err
    }
  }, [refresh])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      if (await refresh()) {
        try {
          const me = await apiFetch<User>('/auth/me/', { token: access.current })
          if (!cancelled) setUser(me)
        } catch {
          /* stay signed out */
        }
      }
      if (!cancelled) setReady(true)
    })()
    return () => {
      cancelled = true
    }
  }, [refresh])

  const startSession = useCallback(async (t: Tokens) => {
    access.current = t.access
    writeRefresh(t.refresh)
    const me = await apiFetch<User>('/auth/me/', { token: t.access })
    setUser(me)
    return me
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const t = await apiFetch<Tokens>('/auth/login/', { method: 'POST', body: { email, password } })
    return startSession(t)
  }, [startSession])

  const register = useCallback(async (input: { email: string; password: string; display_name?: string }) => {
    const res = await apiFetch<Tokens & { user: User }>('/auth/register/', { method: 'POST', body: input })
    return startSession(res)
  }, [startSession])

  const logout = useCallback(async () => {
    const token = readRefresh()
    if (token && access.current) {
      await apiFetch('/auth/logout/', { method: 'POST', body: { refresh: token }, token: access.current }).catch(() => {})
    }
    writeRefresh(null)
    access.current = null
    setUser(null)
  }, [])

  const value = useMemo(() => ({ user, ready, login, register, logout, authFetch }), [user, ready, login, register, logout, authFetch])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

export const isModerator = (u: User | null) => u?.role === 'moderator' || u?.role === 'admin'
