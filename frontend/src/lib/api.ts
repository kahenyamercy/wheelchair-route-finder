/**
 * Thin fetch wrapper for the Django API.
 * - Base URL comes from VITE_API_BASE_URL (public, non-secret).
 * - Parses the backend's {"error": {code, message, details}} envelope.
 * - Applies a timeout and distinguishes "offline" from "server error".
 */

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api').replace(/\/$/, '')

export type ApiErrorCode = 'offline' | 'timeout' | 'server_error' | string

export class ApiError extends Error {
  readonly status: number
  readonly code: ApiErrorCode
  readonly details?: unknown

  constructor(status: number, code: ApiErrorCode, message: string, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown
  timeoutMs?: number
  token?: string | null
}

export async function apiFetch<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { body, timeoutMs = 15000, token, headers, ...rest } = opts

  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    throw new ApiError(0, 'offline', 'You appear to be offline. Check your connection and try again.')
  }

  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  let res: Response
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      signal: rest.signal ?? controller.signal,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined && !(body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...headers,
      },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    })
  } catch (err) {
    if ((err as Error).name === 'AbortError') {
      throw new ApiError(0, 'timeout', 'The server took too long to respond. Please try again.')
    }
    throw new ApiError(0, 'offline', 'Could not reach the server. Check your connection and try again.')
  } finally {
    clearTimeout(timer)
  }

  const text = await res.text()
  const data = text ? safeJson(text) : null

  if (!res.ok) {
    const envelope = (data as { error?: { code?: string; message?: string; details?: unknown } } | null)?.error
    throw new ApiError(
      res.status,
      envelope?.code ?? (res.status >= 500 ? 'server_error' : 'error'),
      envelope?.message ?? 'Something went wrong. Please try again.',
      envelope?.details,
    )
  }
  return data as T
}

function safeJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}
