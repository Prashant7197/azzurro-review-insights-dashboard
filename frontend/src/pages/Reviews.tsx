import { Globe2, Search, ThumbsDown, ThumbsUp, X } from 'lucide-react'
import { api, useApi } from '../api'
import { FilterBar } from '../components/FilterBar'
import {
  Async,
  Card,
  Empty,
  PageHeader,
  Pagination,
  SentimentBadge,
  SyntheticBanner,
  buttonClass,
  labelClass,
  selectClass,
} from '../components/ui'
import { fmtCount, fmtDate, fmtScore, SENTIMENTS } from '../format'
import type { GlobalFilters } from '../routing'
import type { Property, Review } from '../types'

const PAGE_SIZE = 20

const RATINGS: Record<string, { label: string; min?: number; max?: number }> = {
  '': { label: 'Any rating' },
  high: { label: '9 – 10 (excellent)', min: 9 },
  good: { label: '7 – 8.9 (good)', min: 7, max: 8.9 },
  mid: { label: '5 – 6.9 (average)', min: 5, max: 6.9 },
  low: { label: 'Below 5 (poor)', max: 4.9 },
}

const SORTS: Record<string, string> = {
  newest: 'Newest first',
  oldest: 'Oldest first',
  lowest: 'Lowest rating first',
  highest: 'Highest rating first',
}

function scoreClass(score: number) {
  if (score >= 9) return 'bg-[#0f4a96]'
  if (score >= 7) return 'bg-accent'
  if (score >= 5) return 'bg-[#5f6368]'
  return 'bg-bad'
}

function ReviewCard({ r }: { r: Review }) {
  return (
    <article className="border-b border-line py-5 first:pt-0 last:border-0 last:pb-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className={`rounded-lg px-2 py-0.5 text-sm font-semibold text-white tabular ${scoreClass(r.score)}`}>
          {fmtScore(r.score)}
        </span>
        <h3 className="font-medium text-ink">{r.title || 'Untitled review'}</h3>
        {r.sentiment && <SentimentBadge sentiment={r.sentiment} />}
        {r.is_synthetic && (
          <span className="rounded-full border border-warn-line bg-warn-bg px-2 py-0.5 text-xs text-warn-ink">Demo</span>
        )}
        <span className="ml-auto text-xs text-ink-2">{fmtDate(r.review_date)}</span>
      </div>
      <p className="mt-1.5 flex flex-wrap items-center gap-x-2 text-xs text-ink-2">
        <span className="font-medium text-ink">{r.property_name}</span>
        {r.reviewer_country && (
          <span className="inline-flex items-center gap-1">
            · <Globe2 className="size-3" aria-hidden /> {r.reviewer_country}
          </span>
        )}
        {r.traveler_type && <span>· {r.traveler_type}</span>}
        {r.room_type && <span>· {r.room_type}</span>}
      </p>
      <div className="mt-3 space-y-1.5 text-sm">
        {r.liked_text && (
          <p className="flex gap-2">
            <ThumbsUp className="mt-0.5 size-4 shrink-0 text-positive" aria-label="Liked" />
            <span className="whitespace-pre-line text-ink">{r.liked_text}</span>
          </p>
        )}
        {r.disliked_text && (
          <p className="flex gap-2">
            <ThumbsDown className="mt-0.5 size-4 shrink-0 text-negative" aria-label="Disliked" />
            <span className="whitespace-pre-line text-ink">{r.disliked_text}</span>
          </p>
        )}
        {!r.liked_text && !r.disliked_text && <p className="text-ink-2 italic">Rating only — no written comments.</p>}
      </div>
      {r.topics.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {r.topics.map((t) => (
            <span
              key={`${t.topic}-${t.polarity}`}
              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs ring-1 ${
                t.polarity === 'positive' ? 'bg-positive/8 text-ink ring-positive/25' : 'bg-negative/8 text-ink ring-negative/25'
              }`}
            >
              {t.polarity === 'positive' ? (
                <ThumbsUp className="size-3 text-positive" aria-label="praised" />
              ) : (
                <ThumbsDown className="size-3 text-negative" aria-label="complaint" />
              )}
              {t.label}
            </span>
          ))}
        </div>
      )}
    </article>
  )
}

export function Reviews({
  properties,
  filters,
  onFiltersChange,
  params,
  onParamsChange,
  topicOptions,
}: {
  properties: Property[]
  filters: GlobalFilters
  onFiltersChange: (f: GlobalFilters) => void
  params: URLSearchParams
  onParamsChange: (patch: Record<string, string | null>) => void
  topicOptions: { topic: string; label: string }[]
}) {
  const sentiment = params.get('sentiment') ?? ''
  const topic = params.get('topic') ?? ''
  const polarity = topic ? (params.get('polarity') ?? '') : ''
  const rating = RATINGS[params.get('rating') ?? ''] ? (params.get('rating') ?? '') : ''
  const q = params.get('q') ?? ''
  const sort = SORTS[params.get('sort') ?? ''] ? (params.get('sort') ?? 'newest') : 'newest'
  const page = Math.max(1, Number(params.get('page')) || 1)
  // Any filter change returns to the first page.
  const set = (patch: Record<string, string | null>) => onParamsChange({ page: null, ...patch })

  const query = {
    property_id: filters.propertyId,
    date_from: filters.from,
    date_to: filters.to,
    sentiment,
    topic,
    polarity,
    min_score: RATINGS[rating].min,
    max_score: RATINGS[rating].max,
    q,
    sort,
    page,
    page_size: PAGE_SIZE,
  }
  const result = useApi((s) => api.reviews(query, s), JSON.stringify(query))
  const extraFilters = Boolean(sentiment || topic || rating || q)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Guest reviews"
        description="Every review in the database, with what guests liked and disliked and the operational topics they raised."
      />
      <FilterBar
        properties={properties}
        value={filters}
        onChange={(f) => {
          onFiltersChange(f)
        }}
      />

      <form
        key={q}
        className="flex flex-wrap items-end gap-3 rounded-2xl border border-line bg-surface p-3 shadow-sm"
        onSubmit={(e) => {
          e.preventDefault()
          set({ q: String(new FormData(e.currentTarget).get('q') ?? '').trim() || null })
        }}
      >
        <label className={labelClass}>
          Rating
          <select className={selectClass} value={rating} onChange={(e) => set({ rating: e.target.value || null })}>
            {Object.entries(RATINGS).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </select>
        </label>
        <label className={labelClass}>
          Sentiment
          <select className={selectClass} value={sentiment} onChange={(e) => set({ sentiment: e.target.value || null })}>
            <option value="">Any sentiment</option>
            {SENTIMENTS.map((s) => (
              <option key={s.key} value={s.key}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        <label className={labelClass}>
          Topic
          <select
            className={selectClass}
            value={topic}
            onChange={(e) => set({ topic: e.target.value || null, polarity: e.target.value ? polarity || null : null })}
          >
            <option value="">Any topic</option>
            {topicOptions.map((t) => (
              <option key={t.topic} value={t.topic}>
                {t.label}
              </option>
            ))}
          </select>
        </label>
        {topic && (
          <label className={labelClass}>
            Mentioned as
            <select className={selectClass} value={polarity} onChange={(e) => set({ polarity: e.target.value || null })}>
              <option value="">Praise or complaint</option>
              <option value="negative">Complaint</option>
              <option value="positive">Praise</option>
            </select>
          </label>
        )}
        <label className={`${labelClass} min-w-56 flex-1`}>
          Search comments
          <span className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 size-4 text-ink-2" aria-hidden />
            <input
              type="search"
              name="q"
              defaultValue={q}
              className={`${selectClass} w-full pl-9`}
              placeholder="e.g. shower, breakfast, noisy…"
            />
          </span>
        </label>
        <button type="submit" className={buttonClass}>
          Search
        </button>
        <label className={labelClass}>
          Sort
          <select className={selectClass} value={sort} onChange={(e) => set({ sort: e.target.value === 'newest' ? null : e.target.value })}>
            {Object.entries(SORTS).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        {extraFilters && (
          <button
            type="button"
            className="mb-0.5 inline-flex items-center gap-1 rounded-lg px-3 py-2 text-sm text-ink-2 hover:bg-muted hover:text-ink"
            onClick={() => set({ sentiment: null, topic: null, polarity: null, rating: null, q: null, sort: null })}
          >
            <X className="size-4" aria-hidden /> Clear filters
          </button>
        )}
      </form>

      {result.data?.items.some((r) => r.is_synthetic) && <SyntheticBanner />}

      <Card
        title="Reviews"
        description={result.data ? `${fmtCount(result.data.total)} matching reviews` : 'Loading reviews…'}
      >
        <Async state={result}>
          {(d) =>
            d.items.length === 0 ? (
              <Empty title="No reviews match these filters">
                Try a longer period, another property, or clear some filters.
              </Empty>
            ) : (
              <>
                <div className={result.loading ? 'opacity-60 transition-opacity' : ''}>
                  {d.items.map((r) => (
                    <ReviewCard key={r.id} r={r} />
                  ))}
                </div>
                <Pagination
                  page={d.page}
                  pageSize={d.page_size}
                  total={d.total}
                  onPage={(p) => onParamsChange({ page: p > 1 ? String(p) : null })}
                />
              </>
            )
          }
        </Async>
      </Card>
    </div>
  )
}
