import { ChevronRight, MapPin } from 'lucide-react'
import { Link } from 'react-router-dom'
import { formatDistance, type BuildingSummary } from '../lib/buildings'
import { ValueBadge, VerificationBadge } from './AccessBadges'

export function BuildingCard({ building }: { building: BuildingSummary }) {
  const sf = building.access.step_free_entrance
  const known = building.access.counts.yes + building.access.counts.no + building.access.counts.limited
  const total = known + building.access.counts.unknown
  return (
    <Link
      to={`/buildings/${building.id}`}
      className="card group flex gap-4 p-4 no-underline transition-colors duration-200 hover:border-brand-300 hover:bg-brand-50"
    >
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold uppercase tracking-[0.08em] text-brand-600">{building.category_label}</p>
        <h3 className="mt-1 text-xl leading-snug">{building.name}</h3>
        <p className="mt-1 flex items-center gap-1 text-sm text-neutral-600">
          <MapPin className="size-4 shrink-0" aria-hidden="true" />
          <span className="truncate">
            {[building.address, building.coverage_area?.name].filter(Boolean).join(' · ') || 'Address not recorded'}
          </span>
          {building.distance_m != null && <span className="shrink-0">· {formatDistance(building.distance_m)}</span>}
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
          <span className="text-sm font-medium text-neutral-800">Step-free entrance</span>
          <ValueBadge value={sf.value} />
          {sf.value !== 'unknown' && <VerificationBadge status={sf.verification} />}
        </div>
        <p className="mt-2 text-sm text-neutral-600">
          {total > 0 ? `${known} of ${total} accessibility details recorded` : 'No accessibility details recorded yet'}
        </p>
      </div>
      <ChevronRight className="size-5 shrink-0 self-center text-neutral-400 group-hover:text-brand-600" aria-hidden="true" />
    </Link>
  )
}
