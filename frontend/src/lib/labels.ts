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
  returned: { label: 'Sent back', tone: 'bad' },
  active: { label: 'Complete', tone: 'good' },
}
