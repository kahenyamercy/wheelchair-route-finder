import { Link } from 'react-router-dom'

export function NotFoundPage() {
  return (
    <div className="mx-auto w-full max-w-xl px-4 py-16">
      <p className="eyebrow">Page not found</p>
      <h1 className="mt-3 text-4xl">This page does not exist.</h1>
      <Link to="/" className="btn-primary mt-8">Back to the map</Link>
    </div>
  )
}
