import { AlertTriangle, ChevronLeft, ChevronRight, Inbox, Loader2 } from 'lucide-react'
import type { ReactNode } from 'react'
import type { ApiError } from '../api'
import { fmtCount, fmtPct, SENTIMENTS } from '../format'
import type { Sentiment, SentimentSplit } from '../types'

export function PageHeader({ title, description, actions }: { title: string; description: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">{title}</h1>
        <p className="mt-1 max-w-3xl text-sm text-ink-2">{description}</p>
      </div>
      {actions}
    </div>
  )
}

export function Card({
  title,
  description,
  actions,
  children,
  table,
  className = '',
}: {
  title?: string
  description?: ReactNode
  actions?: ReactNode
  children: ReactNode
  /** Accessible table alternative for a chart, shown on demand. */
  table?: ReactNode
  className?: string
}) {
  return (
    <section className={`rounded-2xl border border-line bg-surface p-5 shadow-sm ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="text-base font-semibold text-ink">{title}</h2>}
            {description && <p className="mt-0.5 text-sm text-ink-2">{description}</p>}
          </div>
          {actions}
        </div>
      )}
      {children}
      {table && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer select-none text-ink-2 hover:text-ink">View as table</summary>
          <div className="mt-2 overflow-x-auto">{table}</div>
        </details>
      )}
    </section>
  )
}

export function StatTile({
  label,
  value,
  icon,
  children,
}: {
  label: string
  value: ReactNode
  icon?: ReactNode
  children?: ReactNode
}) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-4 shadow-sm">
      <p className="flex items-center gap-2 text-sm text-ink-2">
        {icon}
        {label}
      </p>
      <p className="mt-1.5 text-3xl font-semibold tracking-tight text-ink tabular">{value}</p>
      {children && <div className="mt-1 text-xs text-ink-2">{children}</div>}
    </div>
  )
}

export function Loading({ label = 'Loading…', compact = false }: { label?: string; compact?: boolean }) {
  return (
    <div className={`flex items-center justify-center gap-2 text-sm text-ink-2 ${compact ? 'py-4' : 'py-10'}`} role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden /> {label}
    </div>
  )
}

export function ErrorMessage({ error, onRetry }: { error: ApiError | { message: string }; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-bad/20 bg-bad-bg px-4 py-3 text-sm">
      <AlertTriangle className="size-4 text-bad" aria-hidden />
      <span className="text-ink">{error.message}</span>
      {onRetry && (
        <button onClick={onRetry} className="ml-auto font-medium text-accent hover:underline">
          Try again
        </button>
      )}
    </div>
  )
}

export function Empty({ title = 'Nothing to show yet', children }: { title?: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-1 py-10 text-center">
      <Inbox className="mb-1 size-6 text-ink-2/60" aria-hidden />
      <p className="text-sm font-medium text-ink">{title}</p>
      {children && <p className="max-w-md text-sm text-ink-2">{children}</p>}
    </div>
  )
}

/** Renders loading / error / content for one API state. */
export function Async<T>({
  state,
  children,
  compact,
}: {
  state: { data: T | null; error: ApiError | null; reload: () => void }
  children: (data: T) => ReactNode
  compact?: boolean
}) {
  if (state.error) return <ErrorMessage error={state.error} onRetry={state.reload} />
  if (!state.data) return <Loading compact={compact} />
  return <>{children(state.data)}</>
}

export function SyntheticBanner() {
  return (
    <div
      role="note"
      className="flex items-start gap-3 rounded-xl border border-warn-line bg-warn-bg px-4 py-3 text-sm text-warn-ink"
    >
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
      <p>
        <strong>Demo data.</strong> These figures include generated sample reviews, not real Booking.com guest
        feedback. Import a review export on the <a href="#/data" className="font-medium underline">Data management</a>{' '}
        page to analyse real reviews.
      </p>
    </div>
  )
}

const BADGE: Record<Sentiment, string> = {
  positive: 'bg-positive/12 text-[#1757ac] ring-positive/30',
  mixed: 'bg-mixed/15 text-[#7a5300] ring-mixed/40',
  neutral: 'bg-muted text-ink-2 ring-neutral/50',
  negative: 'bg-negative/12 text-bad ring-negative/30',
}

export function SentimentBadge({ sentiment }: { sentiment: Sentiment }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium capitalize ring-1 ${BADGE[sentiment]}`}>
      {sentiment}
    </span>
  )
}

/** 100% stacked bar of the sentiment split, with a labelled legend (colour is never the only cue). */
export function SentimentBar({ split, showLegend = true }: { split: SentimentSplit; showLegend?: boolean }) {
  if (!split.analysed) return <p className="text-sm text-ink-2">No reviews in this period.</p>
  return (
    <div className="@container">
      <div className="flex h-3 w-full gap-0.5 overflow-hidden rounded-full bg-muted" aria-hidden>
        {SENTIMENTS.map((s) =>
          split[s.key] ? (
            <div
              key={s.key}
              style={{ width: `${(split[s.key] / split.analysed) * 100}%`, background: s.color }}
              title={`${s.label}: ${split[s.key]}`}
            />
          ) : null,
        )}
      </div>
      {showLegend && (
        <ul className="mt-2 grid grid-cols-1 gap-x-6 gap-y-1 text-xs @xs:grid-cols-2 @2xl:grid-cols-4">
          {SENTIMENTS.map((s) => (
            <li key={s.key} className="flex items-center gap-1.5 text-ink-2">
              <span className="inline-block size-2.5 rounded-sm" style={{ background: s.color }} aria-hidden />
              {s.label}
              <span className="ml-auto font-medium text-ink tabular">
                {fmtPct(split[`${s.key}_pct`], 0)} <span className="text-ink-2">({fmtCount(split[s.key])})</span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number
  pageSize: number
  total: number
  onPage: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const first = total ? (page - 1) * pageSize + 1 : 0
  const last = Math.min(total, page * pageSize)
  return (
    <nav className="mt-4 flex flex-wrap items-center justify-between gap-3 text-sm" aria-label="Pagination">
      <span className="text-ink-2">
        Showing {fmtCount(first)}–{fmtCount(last)} of {fmtCount(total)}
      </span>
      <div className="flex items-center gap-2">
        <button
          className="inline-flex items-center gap-1 rounded-lg border border-line px-3 py-1.5 text-ink hover:bg-muted disabled:opacity-40"
          disabled={page <= 1}
          onClick={() => onPage(page - 1)}
        >
          <ChevronLeft className="size-4" aria-hidden /> Previous
        </button>
        <span className="text-ink-2 tabular">
          Page {page} of {pages}
        </span>
        <button
          className="inline-flex items-center gap-1 rounded-lg border border-line px-3 py-1.5 text-ink hover:bg-muted disabled:opacity-40"
          disabled={page >= pages}
          onClick={() => onPage(page + 1)}
        >
          Next <ChevronRight className="size-4" aria-hidden />
        </button>
      </div>
    </nav>
  )
}

export const selectClass =
  'rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink shadow-xs focus:outline-2 focus:outline-accent'
export const labelClass = 'flex flex-col gap-1 text-xs font-medium text-ink-2'
export const buttonClass =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white shadow-sm hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40'
export const secondaryButtonClass =
  'inline-flex items-center justify-center gap-2 rounded-lg border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-muted disabled:opacity-40'
export const tableClass = 'w-full text-left text-sm tabular'
export const thClass = 'border-b border-line px-3 py-2 text-xs font-medium uppercase tracking-wide text-ink-2'
export const tdClass = 'border-b border-line px-3 py-2'
