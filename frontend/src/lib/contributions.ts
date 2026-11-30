export const VISITOR_BUILDING_QUESTIONS = [
  { type: 'step_free_entrance', label: 'Can a wheelchair user get in without steps?', hint: 'At any entrance, by ramp, level path or lift' },
  { type: 'alternative_entrance', label: 'Is there a separate accessible entrance?' },
  { type: 'ramp', label: 'Is there a ramp?' },
  { type: 'elevator', label: 'Is there a working lift?', hint: 'If the building has more than one floor' },
  { type: 'internal_pathways', label: 'Are corridors and paths inside wide and step-free?' },
  { type: 'accessible_toilet', label: 'Is there an accessible toilet?', hint: 'Wide door, grab rails, space to turn' },
  { type: 'accessible_seating', label: 'Is there accessible seating or space in waiting areas?' },
  { type: 'accessible_parking', label: 'Is there accessible parking?' },
] as const

export const VISITOR_ENTRANCE_QUESTIONS = [
  { type: 'step_free_entrance', label: 'Is this entrance step-free?' },
  { type: 'ramp', label: 'Is there a ramp at this entrance?' },
] as const

export interface ContributionAnswer {
  feature_type: string
  label: string
  value_state: 'yes' | 'no' | 'limited'
  accepted: boolean | null
  current?: { value_state: string; verification_status: string; source: string | null }
}

export interface Contribution {
  id: string
  status: 'pending' | 'accepted' | 'rejected'
  status_label: string
  building: { id: string; name: string }
  entrance: { id: string; name: string } | null
  visited_on: string
  note: string
  created_at: string
  review_comment: string
  reviewed_at: string | null
  answers: ContributionAnswer[]
  photos: { id: string; url: string; width: number; height: number }[]
  contributor?: string
  summary?: { applied: { feature: string }[]; kept_verified: string[]; declined: string[] }
}

export const ANSWER_LABEL: Record<string, string> = { yes: 'Yes', no: 'No', limited: 'Partly', unknown: 'Not recorded yet' }
