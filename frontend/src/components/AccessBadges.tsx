import { BadgeCheck, CircleCheck, CircleHelp, CircleMinus, CircleX, ShieldQuestion } from 'lucide-react'
import type { TriState, Verification } from '../lib/buildings'

/**
 * Accessibility state is always shown as icon + words, never colour alone.
 * "Unknown" is its own neutral state ("Not recorded yet") — never shown as "No".
 */
const VALUE = {
  yes: { label: 'Yes', Icon: CircleCheck, cls: 'bg-success-soft text-[#1f5e3e]' },
  no: { label: 'No', Icon: CircleX, cls: 'bg-danger-soft text-[#8c2a1f]' },
  limited: { label: 'Partly', Icon: CircleMinus, cls: 'bg-accent-50 text-accent-700' },
  unknown: { label: 'Not recorded yet', Icon: CircleHelp, cls: 'bg-neutral-100 text-neutral-700' },
} as const

const VERIFY = {
  verified: { label: 'Checked on site', Icon: BadgeCheck, cls: 'text-success' },
  unverified: { label: 'Not checked yet', Icon: ShieldQuestion, cls: 'text-neutral-600' },
  unknown: { label: 'No data', Icon: ShieldQuestion, cls: 'text-neutral-500' },
} as const

export function ValueBadge({ value, label }: { value: TriState; label?: string }) {
  const v = VALUE[value] ?? VALUE.unknown
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-sm font-semibold ${v.cls}`}>
      <v.Icon className="size-4 shrink-0" aria-hidden="true" />
      {label ?? v.label}
    </span>
  )
}

export function VerificationBadge({ status }: { status: Verification }) {
  const v = VERIFY[status] ?? VERIFY.unknown
  return (
    <span className={`inline-flex items-center gap-1 text-sm font-medium ${v.cls}`}>
      <v.Icon className="size-4 shrink-0" aria-hidden="true" />
      {v.label}
    </span>
  )
}

/** Short text used in map popups and marker titles. */
export function stepFreeText(value: TriState) {
  return value === 'unknown' ? 'step-free entrance not recorded yet' : `step-free entrance: ${VALUE[value].label.toLowerCase()}`
}
