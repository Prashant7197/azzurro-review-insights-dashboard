import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { fmtPct, plural } from '../format'
import type { TopicStat } from '../types'
import { Empty, tableClass, tdClass, thClass } from './ui'

export type TopicMetric = 'complaint' | 'praise' | 'mention'

const METRICS: Record<TopicMetric, { pct: keyof TopicStat; count: keyof TopicStat; color: string; verb: string }> = {
  complaint: { pct: 'complaint_pct', count: 'complaint_count', color: 'var(--negative)', verb: 'complained about' },
  praise: { pct: 'praise_pct', count: 'praise_count', color: 'var(--positive)', verb: 'praised' },
  mention: { pct: 'mention_pct', count: 'mention_count', color: 'var(--accent)', verb: 'mentioned' },
}

/**
 * Horizontal bars: share of all reviews in the period that complained about / praised /
 * mentioned each topic. Percentages come from the API and count each review once per topic.
 */
export function TopicBarChart({
  topics,
  metric,
  limit = 8,
  onSelect,
}: {
  topics: TopicStat[]
  metric: TopicMetric
  limit?: number
  onSelect?: (topic: string) => void
}) {
  const m = METRICS[metric]
  const shown = [...topics]
    .filter((t) => (t[m.count] as number) > 0)
    .sort((a, b) => (b[m.count] as number) - (a[m.count] as number))
    .slice(0, limit)
  if (!shown.length) {
    return <Empty title={`No reviews ${m.verb} any topic in this period`} />
  }

  return (
    <div style={{ height: shown.length * 38 + 8 }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={shown} layout="vertical" margin={{ top: 0, right: 52, left: 0, bottom: 0 }} barCategoryGap={8}>
          <XAxis type="number" hide domain={[0, 'dataMax']} />
          <YAxis
            type="category"
            dataKey="label"
            width={150}
            tickLine={false}
            axisLine={false}
            tick={{ fill: 'var(--text)', fontSize: 13 }}
          />
          <Tooltip
            cursor={{ fill: 'var(--muted-surface)' }}
            content={({ active, payload }) => {
              const t = payload?.[0]?.payload as TopicStat | undefined
              if (!active || !t) return null
              return (
                <div className="max-w-64 rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-md">
                  <p className="mb-1 font-medium text-ink">{t.label}</p>
                  <p className="text-ink-2">
                    {plural(t[m.count] as number, 'review')} {m.verb} it — {fmtPct(t[m.pct] as number | null)} of all
                    reviews in the period
                  </p>
                  {metric === 'complaint' && t.negative_reviews_mentioning > 0 && (
                    <p className="text-ink-2">
                      In {fmtPct(t.pct_of_negative_reviews)} of negative reviews
                    </p>
                  )}
                  {onSelect && <p className="mt-1 text-accent">Click to read these reviews</p>}
                </div>
              )
            }}
          />
          <Bar
            dataKey={m.pct}
            fill={m.color}
            radius={[0, 4, 4, 0]}
            maxBarSize={20}
            cursor={onSelect ? 'pointer' : undefined}
            isAnimationActive={false}
            onClick={onSelect ? (d) => onSelect((d as unknown as { payload: TopicStat }).payload.topic) : undefined}
          >
            <LabelList
              dataKey={m.pct}
              position="right"
              formatter={(v) => fmtPct(v as number)}
              style={{ fill: 'var(--text)', fontSize: 12 }}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function TopicTable({ topics }: { topics: TopicStat[] }) {
  return (
    <table className={tableClass}>
      <thead>
        <tr>
          <th className={thClass}>Topic</th>
          <th className={`${thClass} text-right`}>Mentioned</th>
          <th className={`${thClass} text-right`}>Complaints</th>
          <th className={`${thClass} text-right`}>% of reviews</th>
          <th className={`${thClass} text-right`}>% of negative reviews</th>
          <th className={`${thClass} text-right`}>Praise</th>
          <th className={`${thClass} text-right`}>% of reviews</th>
        </tr>
      </thead>
      <tbody>
        {topics.map((t) => (
          <tr key={t.topic}>
            <td className={tdClass}>{t.label}</td>
            <td className={`${tdClass} text-right`}>{t.mention_count}</td>
            <td className={`${tdClass} text-right`}>{t.complaint_count}</td>
            <td className={`${tdClass} text-right`}>{fmtPct(t.complaint_pct)}</td>
            <td className={`${tdClass} text-right`}>{fmtPct(t.pct_of_negative_reviews)}</td>
            <td className={`${tdClass} text-right`}>{t.praise_count}</td>
            <td className={`${tdClass} text-right`}>{fmtPct(t.praise_pct)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
