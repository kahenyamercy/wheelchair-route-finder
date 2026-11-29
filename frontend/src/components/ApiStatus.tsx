import { CircleAlert, CircleCheck, LoaderCircle } from 'lucide-react'
import { useHealth } from '../lib/queries'

/** Shows whether the backend and spatial database are reachable. Text + icon, never colour alone. */
export function ApiStatus() {
  const { data, isPending, isError } = useHealth()

  if (isPending) {
    return (
      <span role="status" className="inline-flex items-center gap-1.5 text-sm text-neutral-600">
        <LoaderCircle className="size-4 animate-spin" aria-hidden="true" /> Checking service…
      </span>
    )
  }

  const ok = !isError && data?.status === 'ok'
  return (
    <span
      role="status"
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-sm font-medium ${
        ok ? 'bg-success-soft text-success' : 'bg-danger-soft text-danger'
      }`}
    >
      {ok ? <CircleCheck className="size-4" aria-hidden="true" /> : <CircleAlert className="size-4" aria-hidden="true" />}
      {ok ? 'Service online' : 'Service unavailable'}
    </span>
  )
}
