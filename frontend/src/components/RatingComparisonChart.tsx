import { Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmtRating, plural } from '../format'
import type { PropertyPerformance } from '../types'
import { tableClass, tdClass, thClass } from './ui'

const SERIES = [
  { key: 'previous_week_avg', count: 'previous_week_count', label: 'Last week', color: 'var(--previous)' },
  { key: 'current_week_avg', count: 'current_week_count', label: 'This week', color: 'var(--accent)' },
] as const

/** This week vs last week average rating per property (one 0–10 axis). */
export function RatingComparisonChart({ rows }: { rows: PropertyPerformance[] }) {
  return (
    <div className="h-72">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 20, right: 8, left: -20, bottom: 0 }} barCategoryGap="22%" barGap={2}>
          <CartesianGrid stroke="var(--grid)" vertical={false} />
          <XAxis dataKey="name" tickLine={false} axisLine={false} tick={{ fill: 'var(--text-2)', fontSize: 12, width: 72 }} interval={0} height={44} />
          <YAxis domain={[0, 10]} ticks={[0, 2, 4, 6, 8, 10]} tickLine={false} axisLine={false} tick={{ fill: 'var(--text-2)', fontSize: 12 }} />
          <Tooltip
            cursor={{ fill: 'var(--muted-surface)' }}
            content={({ active, payload }) => {
              const p = payload?.[0]?.payload as PropertyPerformance | undefined
              if (!active || !p) return null
              return (
                <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-md">
                  <p className="mb-1 font-medium text-ink">{p.name}</p>
                  {[...SERIES].reverse().map((s) => (
                    <p key={s.key} className="flex items-center gap-2 text-ink-2">
                      <span className="inline-block size-2.5 rounded-sm" style={{ background: s.color }} />
                      {s.label}
                      <span className="ml-auto pl-4 font-medium text-ink tabular">
                        {p[s.key] == null ? 'no reviews' : `${fmtRating(p[s.key])} (${plural(p[s.count], 'review')})`}
                      </span>
                    </p>
                  ))}
                </div>
              )
            }}
          />
          <Legend
            iconType="square"
            iconSize={10}
            wrapperStyle={{ fontSize: 12 }}
            formatter={(value) => <span style={{ color: 'var(--text-2)' }}>{value}</span>}
          />
          {SERIES.map((s) => (
            <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={40} isAnimationActive={false}>
              {s.key === 'current_week_avg' && (
                <LabelList
                  dataKey={s.key}
                  position="top"
                  formatter={(v) => (v == null ? '' : Number(v).toFixed(1))}
                  style={{ fill: 'var(--text)', fontSize: 11 }}
                />
              )}
            </Bar>
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function RatingComparisonTable({ rows }: { rows: PropertyPerformance[] }) {
  return (
    <table className={tableClass}>
      <thead>
        <tr>
          <th className={thClass}>Property</th>
          <th className={`${thClass} text-right`}>This week</th>
          <th className={`${thClass} text-right`}>Reviews</th>
          <th className={`${thClass} text-right`}>Last week</th>
          <th className={`${thClass} text-right`}>Reviews</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.property_id}>
            <td className={tdClass}>{r.name}</td>
            <td className={`${tdClass} text-right`}>{fmtRating(r.current_week_avg)}</td>
            <td className={`${tdClass} text-right`}>{r.current_week_count}</td>
            <td className={`${tdClass} text-right`}>{fmtRating(r.previous_week_avg)}</td>
            <td className={`${tdClass} text-right`}>{r.previous_week_count}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
