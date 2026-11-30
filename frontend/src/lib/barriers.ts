import type { Geometry } from 'geojson'

export const CATEGORIES = [
  { value: 'missing_curb_cut', label: 'Missing kerb cut', hint: 'No dropped kerb where you need to cross' },
  { value: 'broken_ramp', label: 'Broken ramp', hint: 'Cracked, too steep, or ends in a step' },
  { value: 'stairs', label: 'Stairs', hint: 'Steps with no ramp or lift' },
  { value: 'blocked_sidewalk', label: 'Blocked pavement', hint: 'Parked cars, stalls, poles, rubbish' },
  { value: 'open_drainage', label: 'Open drainage', hint: 'Open or broken drain cover' },
  { value: 'construction', label: 'Construction', hint: 'Works closing the path' },
  { value: 'steep_slope', label: 'Steep slope', hint: 'Too steep to go up or down safely' },
  { value: 'uneven_surface', label: 'Uneven surface', hint: 'Potholes, loose stones, broken paving' },
  { value: 'other', label: 'Other', hint: 'Describe it below' },
] as const

export type Category = (typeof CATEGORIES)[number]['value']
export type BarrierStatus = 'pending' | 'approved' | 'rejected' | 'resolved'

export interface Photo {
  id: string
  url: string
  width: number
  height: number
}

export interface HistoryItem {
  from_status: string
  to_status: string
  comment: string
  at: string
}

export interface MyReport {
  id: string
  reference: string
  category: Category
  category_label: string
  description: string
  permanence: 'temporary' | 'permanent'
  observed_on: string
  expires_at: string | null
  location: { lat: number; lng: number }
  geometry: Geometry | null
  avoid_buffer_m: number
  photos: Photo[]
  status: BarrierStatus
  status_label: string
  is_active: boolean
  moderator_comment: string
  resolved_at: string | null
  created_at: string
  history: HistoryItem[]
  duplicate_submission?: boolean
  possible_duplicate?: { reference: string } | null
}

export interface ModerationItem {
  id: string
  reference: string
  category: Category
  category_label: string
  status: BarrierStatus
  status_label: string
  is_active: boolean
  description: string
  permanence: 'temporary' | 'permanent'
  observed_on: string
  created_at: string
  location: { lat: number; lng: number }
  reporter: string
  photo_count: number
  possible_duplicate: { id: string; reference: string; status: string } | null
}

export interface ModerationDetail extends ModerationItem {
  geometry: Geometry | null
  avoid_buffer_m: number
  expires_at: string | null
  moderator_comment: string
  moderated_at: string | null
  resolved_at: string | null
  history: HistoryItem[]
  photos: Photo[]
}

export const STATUS_TEXT: Record<BarrierStatus, string> = {
  pending: 'Waiting for review',
  approved: 'Approved — routes avoid it',
  rejected: 'Not approved',
  resolved: 'Fixed / resolved',
}

/** One id per report draft: re-sending the same draft never creates a duplicate. */
export function newSubmissionId() {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
        const r = (Math.random() * 16) | 0
        return (c === 'x' ? r : (r & 0x3) | 0x8).toString(16)
      })
}
