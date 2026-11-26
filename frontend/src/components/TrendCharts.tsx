import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { fmtDay, fmtPct, fmtRange, fmtRating, SENTIMENTS } from '../format'
import type { TrendPoint } from '../types'
import { Empty, tableClass, tdClass, thClass } from './ui'

const axis = { stroke: 'var(--text-2)', fontSize: 12, tickLine: false, axisLine: false } as const
const grid = { stroke: 'var(--grid)', vertical: false } as const

function periodLabel(p: TrendPoint) {
  return `${fmtRange(p.period_start, p.period_end)}${p.is_partial ? ' (so far)' : ''}`
}

function TooltipBox({ title, rows }: { title: string; rows: { color?: string; label: string; value: string }[] }) {
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-md">
      <p className="mb-1 font-medium text-ink">{title}</p>
      {rows.map((r) => (
        <p key={r.label} className="flex items-center gap-2 text-ink-2">
          {r.color && <span className="inline-block size-2.5 rounded-sm" style={{ background: r.color }} />}
          <span>{r.label}</span>
          <span className="ml-auto pl-4 font-medium text-ink tabular">{r.value}</span>
        </p>
      ))}
    </div>
  )
}

const hasReviews = (points: TrendPoint[]) => points.some((p) => p.review_count > 0)

/** Stacked counts of positive / mixed / neutral / negative reviews per period. */
export function SentimentTrendChart({ points, height = 288 }: { points: TrendPoint[]; height?: number }) {
  if (!hasReviews(points)) return <Empty title="No reviews in this period" />
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={points} margin={{ top: 8, right: 8, left: -16, bottom: 0 }} barCategoryGap="20%">
          <CartesianGrid {...grid} />
          <XAxis dataKey="period_start" tickFormatter={fmtDay} {...axis} minTickGap={12} />
          <YAxis allowDecimals={false} {...axis} />
          <Tooltip
            cursor={{ fill: 'var(--muted-surface)' }}
            content={({ active, payload }) => {
              const p = payload?.[0]?.payload as TrendPoint | undefined
              if (!active || !p) return null
              return (
                <TooltipBox
                  title={periodLabel(p)}
                  rows={[
                    ...SENTIMENTS.map((s) => ({
                      color: s.color,
                      label: s.label,
                      value: `${p[s.key]}${p.review_count ? ` (${Math.round((p[s.key] / p.review_count) * 100)}%)` : ''}`,
                    })),
                    { label: 'Total reviews', value: String(p.review_count) },
                  ]}
                />
              )
            }}
          />
          <Legend
            iconType="square"
            iconSize={10}
            wrapperStyle={{ fontSize: 12 }}
            itemSorter={(item) => SENTIMENTS.findIndex((s) => s.key === item.dataKey)}
            formatter={(value) => <span style={{ color: 'var(--text-2)' }}>{value}</span>}
          />
          {SENTIMENTS.map((s) => (
            <Bar
              key={s.key}
              dataKey={s.key}
              name={s.label}
              stackId="sentiment"
              fill={s.color}
              stroke="var(--surface)"
              strokeWidth={1}
              maxBarSize={36}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

/** Average rating per period; periods without reviews are left as gaps. */
export function RatingTrendChart({ points, height = 288 }: { points: TrendPoint[]; height?: number }) {
  if (!hasReviews(points)) return <Empty title="No reviews in this period" />
  const values = points.map((p) => p.avg_rating).filter((v): v is number => v !== null)
  const low = Math.max(0, Math.floor(Math.min(...values) - 0.5))
  return (
    <div style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid {...grid} />
          <XAxis dataKey="period_start" tickFormatter={fmtDay} {...axis} minTickGap={12} />
          <YAxis domain={[low, 10]} allowDecimals={false} {...axis} />
          <Tooltip
            cursor={{ stroke: 'var(--text-2)', strokeDasharray: '3 3' }}
            content={({ active, payload }) => {
              const p = payload?.[0]?.payload as TrendPoint | undefined
              if (!active || !p) return null
              return (
                <TooltipBox
                  title={periodLabel(p)}
                  rows={[
                    { color: 'var(--accent)', label: 'Average rating', value: fmtRating(p.avg_rating) },
                    { label: 'Reviews', value: String(p.review_count) },
                  ]}
                />
              )
            }}
          />
          <Line
            type="linear"
            dataKey="avg_rating"
            name="Average rating"
            stroke="var(--accent)"
            strokeWidth={2}
            dot={{ r: 3, fill: 'var(--accent)', stroke: 'var(--surface)', strokeWidth: 2 }}
            activeDot={{ r: 5, stroke: 'var(--surface)', strokeWidth: 2 }}
            connectNulls={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function TrendTable({ points }: { points: TrendPoint[] }) {
  return (
    <table className={tableClass}>
      <thead>
        <tr>
          <th className={thClass}>Period</th>
          <th className={`${thClass} text-right`}>Reviews</th>
          <th className={`${thClass} text-right`}>Avg rating</th>
          {SENTIMENTS.map((s) => (
            <th key={s.key} className={`${thClass} text-right`}>
              {s.label}
            </th>
          ))}
          <th className={`${thClass} text-right`}>Positive %</th>
          <th className={`${thClass} text-right`}>Negative %</th>
        </tr>
      </thead>
      <tbody>
        {points.map((p) => (
          <tr key={p.period_start}>
            <td className={tdClass}>{periodLabel(p)}</td>
            <td className={`${tdClass} text-right`}>{p.review_count}</td>
            <td className={`${tdClass} text-right`}>{fmtRating(p.avg_rating)}</td>
            {SENTIMENTS.map((s) => (
              <td key={s.key} className={`${tdClass} text-right`}>
                {p[s.key]}
              </td>
            ))}
            <td className={`${tdClass} text-right`}>{fmtPct(p.positive_pct)}</td>
            <td className={`${tdClass} text-right`}>{fmtPct(p.negative_pct)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
