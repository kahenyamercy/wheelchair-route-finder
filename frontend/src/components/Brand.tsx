import { Link } from 'react-router-dom'

/** Original mark: a gentle path from a start point to an orange destination. */
export function BrandMark({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <rect width="64" height="64" rx="14" fill="#7478b7" />
      <path d="M14 46 C 24 46, 24 30, 34 30 S 44 18, 50 18" fill="none" stroke="#fff" strokeWidth="5" strokeLinecap="round" />
      <circle cx="14" cy="46" r="5" fill="#fff" />
      <circle cx="50" cy="18" r="6" fill="#fc4e00" />
    </svg>
  )
}

export function Brand() {
  return (
    <Link to="/" className="flex min-h-12 items-center gap-3 rounded-lg no-underline" aria-label="Route Finder home">
      <BrandMark />
      <span className="flex flex-col leading-none">
        <span className="font-serif text-xl text-ink">Route Finder</span>
        <span className="mt-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-brand-600">
          Wheelchair access · Nairobi metro
        </span>
      </span>
    </Link>
  )
}
