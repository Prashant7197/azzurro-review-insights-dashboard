import { Building2, ExternalLink, ThumbsDown, ThumbsUp } from 'lucide-react'
import { api, useApi } from '../api'
import { FilterBar } from '../components/FilterBar'
import { Change } from '../components/KpiCards'
import { RatingTrendChart } from '../components/TrendCharts'
import { Async, Card, ErrorMessage, Loading, PageHeader, SentimentBar, SyntheticBanner } from '../components/ui'
import { fmtCount, fmtPct, fmtRange, fmtRating, plural } from '../format'
import type { Property, PropertyPerformance, TopicStat } from '../types'
import type { PageProps } from './Overview'

function TopicList({
  topics,
  polarity,
  onSelect,
}: {
  topics: TopicStat[]
  polarity: 'positive' | 'negative'
  onSelect: (topic: string) => void
}) {
  const key = polarity === 'positive' ? 'praise_count' : 'complaint_count'
  const pctKey = polarity === 'positive' ? 'praise_pct' : 'complaint_pct'
  const top = [...topics].filter((t) => t[key] > 0).sort((a, b) => b[key] - a[key]).slice(0, 4)
  const Icon = polarity === 'positive' ? ThumbsUp : ThumbsDown
  return (
    <div>
      <h4 className="mb-2 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-ink-2">
        <Icon className={`size-3.5 ${polarity === 'positive' ? 'text-positive' : 'text-negative'}`} aria-hidden />
        {polarity === 'positive' ? 'Most praised' : 'Most complained about'}
      </h4>
      {top.length === 0 ? (
        <p className="text-sm text-ink-2">None in this period.</p>
      ) : (
        <ul className="space-y-1.5">
          {top.map((t) => (
            <li key={t.topic}>
              <button
                onClick={() => onSelect(t.topic)}
                className="flex w-full items-center gap-2 rounded-md text-left text-sm hover:bg-muted"
                title="Read these reviews"
              >
                <span className="w-32 shrink-0 truncate text-ink">{t.label}</span>
                <span className="h-1.5 flex-1 rounded-full bg-muted" aria-hidden>
                  <span
                    className="block h-1.5 rounded-full"
                    style={{
                      width: `${t[pctKey] ?? 0}%`,
                      background: polarity === 'positive' ? 'var(--positive)' : 'var(--negative)',
                    }}
                  />
                </span>
                <span className="w-24 shrink-0 text-right text-xs text-ink-2 tabular">
                  {fmtPct(t[pctKey], 0)} · {t[key]}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function PropertyPanel({
  property,
  perf,
  from,
  to,
  openReviews,
}: {
  property: Property
  perf: PropertyPerformance
  from: string
  to: string
  openReviews: PageProps['openReviews']
}) {
  const params = { date_from: from, date_to: to, property_id: property.id }
  const topics = useApi((s) => api.topics(params, s), `t-${property.id}-${from}-${to}`)
  const trend = useApi((s) => api.trends(params, s), `r-${property.id}-${from}-${to}`)
  const open = (extra: Record<string, string>) => openReviews({ property: String(property.id), ...extra })

  return (
    <Card className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-semibold text-ink">
            <Building2 className="size-5 text-accent" aria-hidden /> {property.name}
          </h2>
          {property.booking_url && (
            <a
              href={property.booking_url}
              target="_blank"
              rel="noreferrer"
              className="mt-0.5 inline-flex items-center gap-1 text-xs text-ink-2 hover:text-accent"
            >
              View on Booking.com <ExternalLink className="size-3" aria-hidden />
            </a>
          )}
        </div>
        <button onClick={() => open({})} className="text-sm font-medium text-accent hover:underline">
          Read reviews →
        </button>
      </div>

      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div>
          <dt className="text-xs text-ink-2">Average rating</dt>
          <dd className="text-2xl font-semibold text-ink tabular">{fmtRating(perf.avg_rating)}</dd>
        </div>
        <div>
          <dt className="text-xs text-ink-2">Total reviews</dt>
          <dd className="text-2xl font-semibold text-ink tabular">{fmtCount(perf.review_count)}</dd>
        </div>
        <div>
          <dt className="text-xs text-ink-2">This week</dt>
          <dd className="text-2xl font-semibold text-ink tabular">{fmtRating(perf.current_week_avg)}</dd>
          <dd className="text-xs text-ink-2">{plural(perf.current_week_count, 'review')}</dd>
        </div>
        <div>
          <dt className="text-xs text-ink-2">Last week</dt>
          <dd className="text-2xl font-semibold text-ink tabular">{fmtRating(perf.previous_week_avg)}</dd>
          <dd className="text-xs">
            <Change direction={perf.direction} diff={perf.rating_difference} pct={perf.rating_pct_change} />
          </dd>
        </div>
      </dl>

      <div>
        <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-2">Sentiment distribution</h3>
        <SentimentBar split={perf.sentiment} />
      </div>

      {topics.error ? (
        <ErrorMessage error={topics.error} onRetry={topics.reload} />
      ) : !topics.data ? (
        <Loading compact />
      ) : (
        <div className="grid gap-5 sm:grid-cols-2">
          <TopicList
            topics={topics.data.topics}
            polarity="positive"
            onSelect={(t) => open({ topic: t, polarity: 'positive' })}
          />
          <TopicList
            topics={topics.data.topics}
            polarity="negative"
            onSelect={(t) => open({ topic: t, polarity: 'negative' })}
          />
        </div>
      )}

      <div>
        <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-ink-2">Weekly average rating</h3>
        <Async state={trend} compact>
          {(d) => <RatingTrendChart points={d.points} height={200} />}
        </Async>
      </div>
    </Card>
  )
}

export function Properties({ properties, filters, onFiltersChange, openReviews }: PageProps) {
  const { from, to, propertyId } = filters
  const perf = useApi((s) => api.propertyAnalytics({ date_from: from, date_to: to, as_of: to }, s), `perf-${from}-${to}`)
  const shown = properties.filter((p) => !propertyId || p.id === propertyId)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Property performance"
        description={`Each property on its own: rating, review volume, guest sentiment and what guests praise or criticise · ${fmtRange(from, to)}. Topic percentages are shares of that property's reviews in the period.`}
      />
      <FilterBar properties={properties} value={filters} onChange={onFiltersChange} />
      {perf.data?.contains_synthetic && <SyntheticBanner />}
      <Async state={perf}>
        {(d) => (
          <div className="grid gap-6 2xl:grid-cols-2">
            {shown.map((p) => {
              const row = d.properties.find((r) => r.property_id === p.id)
              return row ? (
                <PropertyPanel key={p.id} property={p} perf={row} from={from} to={to} openReviews={openReviews} />
              ) : null
            })}
          </div>
        )}
      </Async>
    </div>
  )
}
