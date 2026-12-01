import { Crosshair, LoaderCircle, Search, X } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BuildingCard } from '../components/BuildingCard'
import { ApiError } from '../lib/api'
import { useBuildingSearch, useCategories } from '../lib/buildings'
import { GeoError, getCurrentPosition, type GeoFix } from '../lib/geolocation'

export function SearchPage() {
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const category = params.get('category') ?? ''
  const near = params.get('near') === '1'
  const known = params.get('known') === '1'

  const [draft, setDraft] = useState(q)
  const [fix, setFix] = useState<GeoFix | null>(null)
  const [geoState, setGeoState] = useState<{ busy: boolean; error?: string }>({ busy: false })
  const categories = useCategories()

  useEffect(() => setDraft(q), [q])

  // "Near me" needs a position before searching. Coordinates stay in memory, not in the URL.
  useEffect(() => {
    if (!near || fix) return
    let cancelled = false
    setGeoState({ busy: true })
    getCurrentPosition()
      .then((f) => !cancelled && (setFix(f), setGeoState({ busy: false })))
      .catch((err) => {
        if (cancelled) return
        setGeoState({ busy: false, error: err instanceof GeoError ? err.message : 'Could not find your location.' })
        update({ near: '' })
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [near])

  const searchReady = !near || !!fix
  const results = useBuildingSearch(
    { q: q || undefined, category: category || undefined, known: known ? 'true' : undefined, lat: near ? fix?.lat : undefined, lng: near ? fix?.lng : undefined },
    searchReady,
  )
  const items = results.data?.pages.flatMap((p) => p.results) ?? []
  const total = results.data?.pages[0]?.count ?? 0

  function update(next: Record<string, string>) {
    const merged = new URLSearchParams(params)
    for (const [k, v] of Object.entries(next)) (v ? merged.set(k, v) : merged.delete(k))
    setParams(merged, { replace: true })
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    update({ q: draft.trim() })
  }

  const describing = [q && `“${q}”`, category && categories.data?.find((c) => c.value === category)?.label, near && 'near you', known && 'known access only']
    .filter(Boolean)
    .join(' · ')

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-6 lg:py-10">
      <p className="eyebrow">Find a place</p>
      <h1 className="mt-2 text-[34px] lg:text-[44px]">Search buildings</h1>

      <form role="search" onSubmit={onSubmit} className="mt-6 grid gap-3">
        <label htmlFor="q" className="text-sm font-semibold text-neutral-800">Building name or street</label>
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-neutral-500" aria-hidden="true" />
            <input
              id="q"
              type="search"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="e.g. hospital, Moi Avenue"
              className="h-14 w-full rounded-lg border border-neutral-300 bg-white pl-12 pr-4 text-base focus:border-brand-500"
            />
          </div>
          <button type="submit" className="btn-primary">Search</button>
        </div>

        <div className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="category" className="mb-1 block text-sm font-semibold text-neutral-800">Type of place</label>
            <select
              id="category"
              value={category}
              onChange={(e) => update({ category: e.target.value })}
              className="h-12 rounded-lg border border-neutral-300 bg-white px-3 text-base"
            >
              <option value="">All types</option>
              {categories.data?.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label} ({c.count})
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            aria-pressed={near}
            onClick={() => update({ near: near ? '' : '1' })}
            className={near ? 'btn bg-info-700 text-white hover:bg-info-800' : 'btn-secondary'}
          >
            {geoState.busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden="true" /> : <Crosshair className="size-5" aria-hidden="true" />}
            {near ? 'Near me (on)' : 'Near me'}
          </button>
          <label className="flex min-h-12 items-center gap-2 text-[15px]">
            <input type="checkbox" checked={known} onChange={(e) => update({ known: e.target.checked ? '1' : '' })} className="size-5 accent-brand-600" />
            Only known access
          </label>
          {(q || category || near || known) && (
            <button type="button" onClick={() => setParams({}, { replace: true })} className="btn text-neutral-700 hover:bg-neutral-100">
              <X className="size-5" aria-hidden="true" /> Clear
            </button>
          )}
        </div>
      </form>

      {geoState.error && (
        <p role="alert" className="mt-4 rounded-lg bg-danger-soft p-3 text-[#8c2a1f]">{geoState.error}</p>
      )}

      <section aria-labelledby="results-title" className="mt-8">
        <h2 id="results-title" className="sr-only">Results</h2>
        <div aria-live="polite" className="mb-3 text-[15px] text-neutral-700">
          {results.isPending && searchReady && 'Searching…'}
          {results.isSuccess && (total === 0 ? 'No buildings found.' : `${total} building${total === 1 ? '' : 's'}${describing ? ` · ${describing}` : ''}`)}
        </div>

        {results.isError && (
          <div role="alert" className="rounded-lg bg-danger-soft p-4 text-[#8c2a1f]">
            <p>{results.error instanceof ApiError ? results.error.message : 'Search failed.'}</p>
            <button type="button" onClick={() => results.refetch()} className="btn-secondary mt-3">Try again</button>
          </div>
        )}

        {results.isSuccess && total === 0 && (
          <div className="card p-6">
            <h3 className="text-xl">Nothing matched</h3>
            <p className="mt-2 text-neutral-700">
              Try a shorter name, another type of place, or turn off “Near me”. Only places inside the mapped areas are
              listed, and some buildings are not in OpenStreetMap yet.
            </p>
          </div>
        )}

        <ul className="grid gap-3">
          {items.map((b) => (
            <li key={b.id}>
              <BuildingCard building={b} />
            </li>
          ))}
        </ul>

        {results.hasNextPage && (
          <button
            type="button"
            onClick={() => results.fetchNextPage()}
            disabled={results.isFetchingNextPage}
            className="btn-secondary mt-6 w-full"
          >
            {results.isFetchingNextPage ? 'Loading…' : `Show more (${items.length} of ${total})`}
          </button>
        )}
      </section>
    </div>
  )
}
