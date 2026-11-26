import { api, useApi } from '../api'
import { FilterBar } from '../components/FilterBar'
import { KpiCards } from '../components/KpiCards'
import { PropertyCards } from '../components/PropertyCards'
import { RatingComparisonChart, RatingComparisonTable } from '../components/RatingComparisonChart'
import { TopicBarChart, TopicTable } from '../components/TopicBarChart'
import { SentimentTrendChart, TrendTable } from '../components/TrendCharts'
import { Async, Card, PageHeader, SyntheticBanner } from '../components/ui'
import { fmtRange, plural, weekStart } from '../format'
import type { GlobalFilters } from '../routing'
import type { Property } from '../types'

export interface PageProps {
  properties: Property[]
  filters: GlobalFilters
  onFiltersChange: (f: GlobalFilters) => void
  /** Open the review feed with extra filters (e.g. topic=noise&polarity=negative). */
  openReviews: (extra: Record<string, string>) => void
}

export function Overview({ properties, filters, onFiltersChange, openReviews }: PageProps) {
  const { propertyId, from, to } = filters
  const key = `${propertyId}-${from}-${to}`
  const summary = useApi((s) => api.summary({ as_of: to, property_id: propertyId }, s), `sum-${propertyId}-${to}`)
  const byProperty = useApi((s) => api.propertyAnalytics({ date_from: from, date_to: to, as_of: to }, s), `prop-${from}-${to}`)
  const trend = useApi((s) => api.trends({ date_from: from, date_to: to, property_id: propertyId }, s), `trend-${key}`)
  const topics = useApi((s) => api.topics({ date_from: from, date_to: to, property_id: propertyId }, s), `topics-${key}`)

  const synthetic = [summary.data, byProperty.data, trend.data, topics.data].some((d) => d?.contains_synthetic)
  const scope = properties.find((p) => p.id === propertyId)?.name ?? 'All properties'
  const period = fmtRange(from, to)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Operations overview"
        description="How guests rated our four properties this week compared with last week, and what they are raising most often."
      />
      <FilterBar properties={properties} value={filters} onChange={onFiltersChange} />
      {synthetic && <SyntheticBanner />}

      <section aria-label="This week at a glance" className="space-y-2">
        <h2 className="text-sm font-medium text-ink-2">
          {scope} · this week ({fmtRange(weekStart(to), to)}) compared with last week
        </h2>
        <Async state={summary}>{(d) => <KpiCards data={d} />}</Async>
      </section>

      <section aria-label="Property performance" className="space-y-2">
        <h2 className="text-sm font-medium text-ink-2">Property performance · {period} · click a property to focus on it</h2>
        <Async state={byProperty}>
          {(d) => (
            <PropertyCards
              rows={d.properties}
              selectedId={propertyId}
              onSelect={(id) => onFiltersChange({ ...filters, propertyId: id })}
            />
          )}
        </Async>
      </section>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card
          title="Rating comparison"
          description="Average rating out of 10, this week vs last week, for each property"
          table={byProperty.data && <RatingComparisonTable rows={byProperty.data.properties} />}
        >
          <Async state={byProperty}>{(d) => <RatingComparisonChart rows={d.properties} />}</Async>
        </Card>
        <Card
          title="Positive and negative reviews"
          description={`${scope} · reviews per week by sentiment · ${period}`}
          table={trend.data && <TrendTable points={trend.data.points} />}
        >
          <Async state={trend}>{(d) => <SentimentTrendChart points={d.points} />}</Async>
        </Card>
      </div>

      <Card
        title="Most common operational complaints"
        description={
          topics.data
            ? `${scope} · ${period} · share of all ${plural(topics.data.total_reviews, 'review')} that complained about each topic. Click a bar to read them.`
            : undefined
        }
        table={topics.data && <TopicTable topics={topics.data.topics} />}
      >
        <Async state={topics}>
          {(d) => (
            <TopicBarChart
              topics={d.topics}
              metric="complaint"
              onSelect={(topic) => openReviews({ topic, polarity: 'negative' })}
            />
          )}
        </Async>
      </Card>
    </div>
  )
}
