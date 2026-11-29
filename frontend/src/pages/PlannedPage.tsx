import { ArrowLeft, Hammer } from 'lucide-react'
import { Link } from 'react-router-dom'

interface Props {
  title: string
  phase: number
  summary: string
  features: string[]
}

/**
 * Honest placeholder for a page whose backend is not built yet.
 * It states what will come and when, and offers no controls that do nothing.
 */
export function PlannedPage({ title, phase, summary, features }: Props) {
  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-10 lg:py-16">
      <p className="eyebrow">Planned · phase {phase}</p>
      <h1 className="mt-3 text-4xl">{title}</h1>
      <p className="mt-4 text-lg leading-relaxed text-neutral-700">{summary}</p>

      <div className="card mt-8 p-6">
        <div className="flex items-center gap-3">
          <span className="flex size-10 items-center justify-center rounded-full bg-info-50 text-info-700">
            <Hammer className="size-5" aria-hidden="true" />
          </span>
          <h2 className="text-xl">What this page will do</h2>
        </div>
        <ul className="mt-4 list-disc space-y-1.5 pl-6 text-neutral-800">
          {features.map((f) => (
            <li key={f}>{f}</li>
          ))}
        </ul>
      </div>

      <Link to="/" className="btn-secondary mt-8">
        <ArrowLeft className="size-5" aria-hidden="true" /> Back to the map
      </Link>
    </div>
  )
}
