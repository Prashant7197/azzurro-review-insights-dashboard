import { ArrowDownRight, ArrowRight, ArrowUpRight, CalendarDays, MessageSquare, Minus, Star, ThumbsDown, ThumbsUp } from 'lucide-react'
import { fmtDay, fmtPct, fmtRange, fmtRating, fmtSigned, plural } from '../format'
import type { Direction, Summary } from '../types'
import { StatTile } from './ui'

export function Change({ direction, diff, pct }: { direction: Direction; diff: number | null; pct?: number | null }) {
  if (direction === null) return <span className="text-ink-2">—</span>
  const Icon = direction === 'up' ? ArrowUpRight : direction === 'down' ? ArrowDownRight : ArrowRight
  const color = direction === 'up' ? 'text-good' : direction === 'down' ? 'text-bad' : 'text-ink-2'
  return (
    <span className={`inline-flex items-center gap-1 ${color}`}>
      <Icon className="size-4 shrink-0" aria-hidden />
      {fmtSigned(diff)}
      {pct != null && <span className="text-xs">({fmtPct(pct)})</span>}
      <span className="sr-only">{direction === 'flat' ? 'no change' : direction}</span>
    </span>
  )
}

export function KpiCards({ data }: { data: Summary }) {
  const { current_week: cur, previous_week: prev, current_week_sentiment: s, previous_week_sentiment: ps } = data
  const ChangeIcon =
    data.direction === 'up' ? ArrowUpRight : data.direction === 'down' ? ArrowDownRight : data.direction === 'flat' ? ArrowRight : Minus
  const changeColor = data.direction === 'up' ? 'text-good' : data.direction === 'down' ? 'text-bad' : 'text-ink-2'
  const changeText =
    data.direction === 'up'
      ? 'Improved on last week'
      : data.direction === 'down'
        ? 'Declined on last week'
        : data.direction === 'flat'
          ? 'Steady on last week'
          : 'Needs reviews in both weeks'
  const weekLabel = `${fmtDay(cur.start)} – ${cur.is_partial ? `${fmtDay(cur.end)} (so far)` : fmtDay(cur.end)}`

  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
      <StatTile label="This week's average rating" value={fmtRating(cur.avg_rating)} icon={<Star className="size-4" aria-hidden />}>
        {weekLabel}
      </StatTile>
      <StatTile label="Last week's average rating" value={fmtRating(prev.avg_rating)} icon={<CalendarDays className="size-4" aria-hidden />}>
        {fmtRange(prev.start, prev.end)} · {plural(prev.review_count, 'review')}
      </StatTile>
      <StatTile
        label="Week-over-week change"
        value={
          <span className={`inline-flex items-center gap-1 ${changeColor}`}>
            <ChangeIcon className="size-7" aria-hidden />
            {fmtSigned(data.rating_difference)}
          </span>
        }
      >
        <span className={changeColor}>{changeText}</span>
        {data.rating_pct_change != null && <> · {fmtSigned(data.rating_pct_change).replace(/\.\d+$/, (m) => m.slice(0, 2))}%</>}
      </StatTile>
      <StatTile label="Reviews this week" value={cur.review_count} icon={<MessageSquare className="size-4" aria-hidden />}>
        Last week {plural(prev.review_count, 'review')}
      </StatTile>
      <StatTile
        label="Positive reviews this week"
        value={s.positive}
        icon={<ThumbsUp className="size-4 text-positive" aria-hidden />}
      >
        {fmtPct(s.positive_pct)} of this week · last week {ps.positive}
      </StatTile>
      <StatTile
        label="Negative reviews this week"
        value={s.negative}
        icon={<ThumbsDown className="size-4 text-negative" aria-hidden />}
      >
        {fmtPct(s.negative_pct)} of this week · last week {ps.negative}
      </StatTile>
    </div>
  )
}
