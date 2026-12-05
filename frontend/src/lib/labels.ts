import type { DocumentCategory, EmploymentType, Gender, OnboardingStatus } from '@/api/types'

export const EMPLOYMENT_TYPES: Record<EmploymentType, string> = {
  full_time: 'Full-time',
  intern: 'Intern',
  contract: 'Contract',
  consultant: 'Consultant',
}

export const GENDERS: Record<Gender, string> = {
  female: 'Female',
  male: 'Male',
  non_binary: 'Non-binary',
  prefer_not_to_say: 'Prefer not to say',
}

export const DOCUMENT_CATEGORIES: Record<DocumentCategory, string> = {
  id_proof: 'ID proof',
  address_proof: 'Address proof',
  education: 'Education',
  experience: 'Experience',
  photo: 'Photo',
  offer_letter: 'Offer letter',
  exit_letter: 'Relieving and experience letter',
  other: 'Other',
}

const dateFmt = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })

/** "2026-11-02" → "2 Nov 2026". Plain dates have no time zone, so format them as UTC. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  return dateFmt.format(new Date(`${value}T00:00:00Z`))
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

export const ONBOARDING_STATUS: Record<OnboardingStatus, { label: string; tone: 'neutral' | 'brand' | 'attention' | 'good' | 'bad' }> = {
  invited: { label: 'Invited', tone: 'neutral' },
  in_progress: { label: 'In progress', tone: 'brand' },
  submitted: { label: 'Ready for review', tone: 'attention' },
  offer_released: { label: 'Offer letter sent', tone: 'brand' },
  offer_signed: { label: 'Signed offer to approve', tone: 'attention' },
  returned: { label: 'Sent back', tone: 'bad' },
  active: { label: 'Complete', tone: 'good' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
}

export const EXIT_TYPES: Record<import('@/api/types').ExitType, string> = {
  resignation: 'Resignation',
  termination: 'Termination',
  contract_end: 'End of contract',
  absconding: 'Absconding',
  other: 'Other',
}

export const EXIT_STATUS: Record<import('@/api/types').ExitStatus, { label: string; tone: 'neutral' | 'brand' | 'attention' | 'good' | 'bad' }> = {
  requested: { label: 'Waiting for HR', tone: 'attention' },
  scheduled: { label: 'Serving notice', tone: 'brand' },
  completed: { label: 'Left', tone: 'neutral' },
  cancelled: { label: 'Cancelled', tone: 'neutral' },
}

/** "in 12 days", "tomorrow", "today", "3 days ago" for a last working day. */
export function daysLeftLabel(days: number | null | undefined): string {
  if (days === null || days === undefined) return ''
  if (days === 0) return 'Last day today'
  if (days === 1) return 'Last day tomorrow'
  if (days > 1) return `${days} days to go`
  return days === -1 ? 'Last day was yesterday' : `Last day was ${-days} days ago`
}
