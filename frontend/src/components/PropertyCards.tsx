import { Building2 } from 'lucide-react'
import { fmtCount, fmtRating } from '../format'
import type { PropertyPerformance } from '../types'
import { Change } from './KpiCards'
import { SentimentBar } from './ui'

/** One card per property: rating for the period, this week vs last week, sentiment split. */
export function PropertyCards({
  rows,
  selectedId,
  onSelect,
}: {
  rows: PropertyPerformance[]
  selectedId: number | null
  onSelect: (id: number | null) => void
}) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {rows.map((p) => {
        const selected = p.property_id === selectedId
        return (
          <button
            key={p.property_id}
            onClick={() => onSelect(selected ? null : p.property_id)}
            aria-pressed={selected}
            title={selected ? 'Show all properties' : `Focus the dashboard on ${p.name}`}
            className={`flex flex-col rounded-2xl border bg-surface p-4 text-left shadow-sm transition hover:border-accent/50 hover:shadow-md ${
              selected ? 'border-accent ring-2 ring-accent/20' : 'border-line'
            }`}
          >
            <span className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Building2 className="size-4 text-accent" aria-hidden />
              {p.name}
            </span>
            <span className="mt-3 flex items-baseline gap-2">
              <span className="text-3xl font-semibold tracking-tight text-ink tabular">{fmtRating(p.avg_rating)}</span>
              <span className="text-xs text-ink-2">avg · {fmtCount(p.review_count)} reviews</span>
            </span>
            <span className="mt-3 grid grid-cols-3 gap-2 text-xs">
              <span>
                <span className="block text-ink-2">This week</span>
                <span className="font-medium text-ink tabular">{fmtRating(p.current_week_avg)}</span>
              </span>
              <span>
                <span className="block text-ink-2">Last week</span>
                <span className="font-medium text-ink tabular">{fmtRating(p.previous_week_avg)}</span>
              </span>
              <span>
                <span className="block text-ink-2">Change</span>
                <span className="font-medium tabular">
                  <Change direction={p.direction} diff={p.rating_difference} />
                </span>
              </span>
            </span>
            <span className="mt-4 block">
              <SentimentBar split={p.sentiment} showLegend={false} />
              <span className="mt-1.5 flex justify-between text-xs text-ink-2 tabular">
                <span>{p.sentiment.positive} positive</span>
                <span>{p.sentiment.negative} negative</span>
              </span>
            </span>
          </button>
        )
      })}
    </div>
  )
}
