import { Lightbulb } from 'lucide-react'
import { useState } from 'react'
import { api, useApi } from '../api'
import { FilterBar } from '../components/FilterBar'
import { TopicBarChart, TopicTable } from '../components/TopicBarChart'
import { SentimentTrendChart, TrendTable } from '../components/TrendCharts'
import {
  Async,
  Card,
  ErrorMessage,
  Loading,
  PageHeader,
  SentimentBar,
  SyntheticBanner,
  tableClass,
  tdClass,
  thClass,
} from '../components/ui'
import { fmtCount, fmtPct, fmtRange, fmtRating, plural, weekStart } from '../format'
import type { Topics, Trend } from '../types'
import type { PageProps } from './Overview'

/** Plain-language findings. Every number comes from the API and is shown with its counts. */
function findings(week: Topics, range: Topics, trend: Trend, period: string): string[] {
  const out: string[] = []
  const neg = week.negative_reviews
  const topWeek = [...week.topics].sort((a, b) => b.negative_reviews_mentioning - a.negative_reviews_mentioning)[0]
  if (neg === 0) {
    out.push(
      week.total_reviews
        ? `No negative reviews so far this week (${plural(week.total_reviews, 'review')} received).`
        : 'No reviews have been received so far this week.',
    )
  } else if (topWeek && topWeek.negative_reviews_mentioning > 0) {
    out.push(
      `${fmtPct(topWeek.pct_of_negative_reviews, 0)} of negative reviews this week mentioned ${topWeek.label.toLowerCase()} ` +
        `(${topWeek.negative_reviews_mentioning} of ${neg}).`,
    )
  } else {
    out.push(`${plural(neg, 'negative review')} this week, none naming a specific operational topic.`)
  }

  const s = trend.totals.sentiment
  if (s.analysed) {
    out.push(
      `${fmtPct(s.positive_pct, 0)} of reviews in ${period} were positive and ${fmtPct(s.negative_pct, 0)} negative ` +
        `(${fmtCount(s.analysed)} reviews, average rating ${fmtRating(trend.totals.avg_rating)}).`,
    )
  }
  const complaint = [...range.topics].sort((a, b) => b.complaint_count - a.complaint_count)[0]
  if (complaint?.complaint_count) {
    out.push(
      `${complaint.label} was the most common complaint: ${complaint.complaint_count} of ${fmtCount(range.total_reviews)} reviews ` +
        `(${fmtPct(complaint.complaint_pct, 0)}).`,
    )
  }
  const praise = [...range.topics].sort((a, b) => b.praise_count - a.praise_count)[0]
  if (praise?.praise_count) {
    out.push(
      `${praise.label} was the most appreciated: praised in ${praise.praise_count} of ${fmtCount(range.total_reviews)} reviews ` +
        `(${fmtPct(praise.praise_pct, 0)}).`,
    )
  }
  return out
}

function PropertyTopicMatrix({ from, to, openReviews, properties }: Pick<PageProps, 'openReviews' | 'properties'> & { from: string; to: string }) {
  const [metric, setMetric] = useState<'complaint' | 'praise'>('complaint')
  const all = useApi(
    (s) => Promise.all(properties.map((p) => api.topics({ property_id: p.id, date_from: from, date_to: to }, s))),
    `matrix-${from}-${to}-${properties.map((p) => p.id).join(',')}`,
  )
  const pctKey = metric === 'complaint' ? 'complaint_pct' : 'praise_pct'
  const countKey = metric === 'complaint' ? 'complaint_count' : 'praise_count'

  return (
    <Card
      title="Property-wise topic comparison"
      description={`Share of each property's reviews that ${metric === 'complaint' ? 'complained about' : 'praised'} each topic · ${fmtRange(from, to)}. Click a cell to read the reviews.`}
      actions={
        <div className="inline-flex rounded-lg border border-line p-0.5 text-sm" role="group" aria-label="Measure">
          {(['complaint', 'praise'] as const).map((m) => (
            <button
              key={m}
              onClick={() => setMetric(m)}
              aria-pressed={metric === m}
              className={`rounded-md px-3 py-1 ${metric === m ? 'bg-accent text-white' : 'text-ink-2 hover:text-ink'}`}
            >
              {m === 'complaint' ? 'Complaints' : 'Praise'}
            </button>
          ))}
        </div>
      }
    >
      {all.error ? (
        <ErrorMessage error={all.error} onRetry={all.reload} />
      ) : !all.data ? (
        <Loading />
      ) : (
        (() => {
          const data = all.data
          const topics = data[0]?.topics.map((t) => ({ topic: t.topic, label: t.label })) ?? []
          const max = Math.max(1, ...data.flatMap((d) => d.topics.map((t) => t[pctKey] ?? 0)))
          const color = metric === 'complaint' ? '236, 70, 71' : '37, 125, 224'
          return (
            <div className="overflow-x-auto">
              <table className={tableClass}>
                <thead>
                  <tr>
                    <th className={thClass}>Topic</th>
                    {properties.map((p, i) => (
                      <th key={p.id} className={`${thClass} text-center`}>
                        {p.name}
                        <span className="block font-normal normal-case tracking-normal">
                          {plural(data[i].total_reviews, 'review')}
                        </span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {topics.map(({ topic, label }) => (
                    <tr key={topic}>
                      <td className={`${tdClass} whitespace-nowrap`}>{label}</td>
                      {properties.map((p, i) => {
                        const t = data[i].topics.find((x) => x.topic === topic)
                        const v = t?.[pctKey] ?? null
                        const n = t?.[countKey] ?? 0
                        const strength = v ? 0.12 + 0.6 * (v / max) : 0
                        return (
                          <td key={p.id} className="border-b border-line p-1 text-center">
                            <button
                              disabled={!n}
                              onClick={() =>
                                openReviews({ property: String(p.id), topic, polarity: metric === 'complaint' ? 'negative' : 'positive' })
                              }
                              className="w-full rounded-md px-2 py-1.5 text-sm text-ink enabled:hover:ring-2 enabled:hover:ring-accent/40 disabled:cursor-default"
                              style={{ background: strength ? `rgba(${color}, ${strength})` : undefined }}
                              title={`${p.name} · ${label}: ${plural(n, 'review')}`}
                            >
                              {v == null ? '—' : fmtPct(v, 0)}
                              <span className="ml-1 text-xs text-ink-2">({n})</span>
                            </button>
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        })()
      )}
    </Card>
  )
}

export function Insights({ properties, filters, onFiltersChange, openReviews }: PageProps) {
  const { propertyId, from, to } = filters
  const key = `${propertyId}-${from}-${to}`
  const week = { date_from: weekStart(to), date_to: to, property_id: propertyId }
  const weekTopics = useApi((s) => api.topics(week, s), `wt-${propertyId}-${to}`)
  const topics = useApi((s) => api.topics({ date_from: from, date_to: to, property_id: propertyId }, s), `it-${key}`)
  const trend = useApi((s) => api.trends({ date_from: from, date_to: to, property_id: propertyId }, s), `itr-${key}`)
  const scope = properties.find((p) => p.id === propertyId)?.name ?? 'All properties'
  const period = fmtRange(from, to)
  const synthetic = [weekTopics.data, topics.data, trend.data].some((d) => d?.contains_synthetic)
  const firstError = weekTopics.error ?? topics.error ?? trend.error

  return (
    <div className="space-y-6">
      <PageHeader
        title="Review insights"
        description="What guests talk about most, what they complain about and what they appreciate. Percentages count each review once per topic."
      />
      <FilterBar properties={properties} value={filters} onChange={onFiltersChange} />
      {synthetic && <SyntheticBanner />}

      <Card title="Key findings" description={`${scope} · ${period}`}>
        {firstError ? (
          <ErrorMessage
            error={firstError}
            onRetry={() => {
              weekTopics.reload()
              topics.reload()
              trend.reload()
            }}
          />
        ) : !weekTopics.data || !topics.data || !trend.data ? (
          <Loading compact />
        ) : (
          <ul className="space-y-2">
            {findings(weekTopics.data, topics.data, trend.data, period).map((f) => (
              <li key={f} className="flex gap-3 rounded-xl bg-accent-soft/60 px-4 py-3 text-sm text-ink">
                <Lightbulb className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
                {f}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <div className="grid gap-6 xl:grid-cols-[1fr_2fr]">
        <Card title="Overall sentiment" description={`${scope} · ${period}`}>
          <Async state={trend}>
            {(d) => (
              <div className="space-y-4">
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-semibold text-ink tabular">{fmtCount(d.totals.review_count)}</span>
                  <span className="text-sm text-ink-2">reviews · average rating {fmtRating(d.totals.avg_rating)}</span>
                </div>
                <SentimentBar split={d.totals.sentiment} />
              </div>
            )}
          </Async>
        </Card>
        <Card
          title="Positive and negative review trends"
          description={`${scope} · reviews per week by sentiment`}
          table={trend.data && <TrendTable points={trend.data.points} />}
        >
          <Async state={trend}>{(d) => <SentimentTrendChart points={d.points} height={240} />}</Async>
        </Card>
      </div>

      <Card
        title="Most frequently mentioned topics"
        description={`${scope} · share of reviews that mention each topic, positively or negatively`}
        table={topics.data && <TopicTable topics={topics.data.topics} />}
      >
        <Async state={topics}>{(d) => <TopicBarChart topics={d.topics} metric="mention" limit={12} />}</Async>
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <Card title="Common customer complaints" description={`${scope} · share of reviews complaining about each topic`}>
          <Async state={topics}>
            {(d) => (
              <TopicBarChart topics={d.topics} metric="complaint" onSelect={(t) => openReviews({ topic: t, polarity: 'negative' })} />
            )}
          </Async>
        </Card>
        <Card title="Most appreciated services" description={`${scope} · share of reviews praising each topic`}>
          <Async state={topics}>
            {(d) => (
              <TopicBarChart topics={d.topics} metric="praise" onSelect={(t) => openReviews({ topic: t, polarity: 'positive' })} />
            )}
          </Async>
        </Card>
      </div>

      <PropertyTopicMatrix from={from} to={to} properties={properties} openReviews={openReviews} />
    </div>
  )
}
