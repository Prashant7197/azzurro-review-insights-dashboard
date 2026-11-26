import type { Sentiment } from './types'

const dayFmt = new Intl.DateTimeFormat('en-AU', { day: 'numeric', month: 'short' })
const fullFmt = new Intl.DateTimeFormat('en-AU', { day: 'numeric', month: 'short', year: 'numeric' })
const timeFmt = new Intl.DateTimeFormat('en-AU', {
  day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: 'Australia/Sydney',
})

// API dates are plain YYYY-MM-DD (Sydney local); parse without a time-zone shift.
function parseDate(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export const fmtDay = (iso: string) => dayFmt.format(parseDate(iso))
export const fmtDate = (iso: string) => fullFmt.format(parseDate(iso))
export const fmtRange = (a: string, b: string) => (a === b ? fmtDate(a) : `${fmtDay(a)} – ${fmtDate(b)}`)
export const fmtTimestamp = (iso: string) => timeFmt.format(new Date(iso))

export const fmtRating = (v: number | null | undefined) => (v == null ? '—' : v.toFixed(2))
export const fmtScore = (v: number) => (Number.isInteger(v) ? v.toFixed(0) : v.toFixed(1))
export const fmtPct = (v: number | null | undefined, digits = 1) => (v == null ? '—' : `${v.toFixed(digits)}%`)
export const fmtCount = (n: number) => n.toLocaleString('en-AU')
export const fmtSigned = (v: number | null | undefined) =>
  v == null ? '—' : `${v > 0 ? '+' : v < 0 ? '−' : '±'}${Math.abs(v).toFixed(2)}`
export const plural = (n: number, word: string, many = `${word}s`) => `${fmtCount(n)} ${n === 1 ? word : many}`

/** Today's date in Sydney as YYYY-MM-DD. */
export function sydneyToday(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Australia/Sydney' }).format(new Date())
}

function utc(iso: string): Date {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(Date.UTC(y, m - 1, d))
}

export function addDays(iso: string, days: number): string {
  const d = utc(iso)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

/** Monday of the Monday–Sunday reporting week containing `iso`. */
export function weekStart(iso: string): string {
  return addDays(iso, -((utc(iso).getUTCDay() + 6) % 7))
}

/** Monday `weeks - 1` reporting weeks before the week containing `end`. */
export function rangeStart(end: string, weeks: number): string {
  return addDays(weekStart(end), -7 * (weeks - 1))
}

export const SENTIMENTS: { key: Sentiment; label: string; color: string }[] = [
  { key: 'positive', label: 'Positive', color: 'var(--positive)' },
  { key: 'mixed', label: 'Mixed', color: 'var(--mixed)' },
  { key: 'neutral', label: 'Neutral', color: 'var(--neutral)' },
  { key: 'negative', label: 'Negative', color: 'var(--negative)' },
]

/** Plain-language names for import fields, so staff never see internal column names. */
const FIELD_LABELS: Record<string, string> = {
  score: 'Rating',
  review_date: 'Review date',
  submitted_at: 'Review date',
  property: 'Property',
  external_id: 'Review ID',
  liked_text: 'Liked',
  disliked_text: 'Disliked',
  reviewer_country: 'Country',
  reviewer_name: 'Guest name',
}

export const fieldLabel = (field: string | null) =>
  field ? (FIELD_LABELS[field] ?? field.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())) : 'Row'

/** Strip a leading "field: " that the API puts in front of messages. */
export const friendlyMessage = (message: string) => message.replace(/^[a-z_]+: /, '')
