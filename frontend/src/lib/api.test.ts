import { describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch } from './api'

describe('apiFetch', () => {
  it('returns parsed JSON on success and sends the bearer token', async () => {
    const fetchFn = vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 200 }))
    vi.stubGlobal('fetch', fetchFn)
    await expect(apiFetch('/x/', { token: 'abc' })).resolves.toEqual({ ok: true })
    const init = (fetchFn.mock.calls[0] as unknown[])[1] as RequestInit
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer abc')
  })

  it('maps the backend error envelope onto ApiError', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(
      JSON.stringify({ error: { code: 'validation_error', message: 'Check fields', details: { lat: ['bad'] } } }),
      { status: 400 },
    )))
    const err = await apiFetch('/x/').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({ status: 400, code: 'validation_error', message: 'Check fields' })
  })

  it('reports a network failure as offline', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    await expect(apiFetch('/x/')).rejects.toMatchObject({ code: 'offline' })
  })

  it('short-circuits when the browser says it is offline', async () => {
    const fetchFn = vi.fn()
    vi.stubGlobal('fetch', fetchFn)
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    await expect(apiFetch('/x/')).rejects.toMatchObject({ code: 'offline' })
    expect(fetchFn).not.toHaveBeenCalled()
  })

  it('times out slow requests', async () => {
    vi.stubGlobal('fetch', vi.fn((_: unknown, init: RequestInit) => new Promise((_r, reject) => {
      init.signal?.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), { name: 'AbortError' })))
    })))
    await expect(apiFetch('/x/', { timeoutMs: 20 })).rejects.toMatchObject({ code: 'timeout' })
  })

  it('treats a non-JSON 500 as a server error', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('<html>oops</html>', { status: 502 })))
    await expect(apiFetch('/x/')).rejects.toMatchObject({ status: 502, code: 'server_error' })
  })
})
