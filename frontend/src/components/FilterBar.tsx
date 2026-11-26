import { RotateCcw } from 'lucide-react'
import { fmtRange, rangeStart, sydneyToday } from '../format'
import { DEFAULT_WEEKS, type GlobalFilters } from '../routing'
import type { Property } from '../types'
import { labelClass, selectClass } from './ui'

const PRESETS = [1, 4, 12, 26]

/** Property + date range filter shared by all analytics pages (kept in the URL). */
export function FilterBar({
  properties,
  value,
  onChange,
  showProperty = true,
}: {
  properties: Property[]
  value: GlobalFilters
  onChange: (v: GlobalFilters) => void
  showProperty?: boolean
}) {
  const today = sydneyToday()
  const preset = PRESETS.find((w) => value.to === today && value.from === rangeStart(today, w))
  const isDefault = !value.propertyId && preset === DEFAULT_WEEKS

  return (
    <div className="flex flex-wrap items-end gap-3 rounded-2xl border border-line bg-surface p-3 shadow-sm">
      {showProperty && (
        <label className={labelClass}>
          Property
          <select
            className={selectClass}
            value={value.propertyId ?? ''}
            onChange={(e) => onChange({ ...value, propertyId: e.target.value ? Number(e.target.value) : null })}
          >
            <option value="">All properties</option>
            {properties.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label className={labelClass}>
        Period
        <select
          className={selectClass}
          value={preset ?? 'custom'}
          onChange={(e) => {
            if (e.target.value !== 'custom') onChange({ ...value, from: rangeStart(today, Number(e.target.value)), to: today })
          }}
        >
          {PRESETS.map((w) => (
            <option key={w} value={w}>
              {w === 1 ? 'This week' : `Last ${w} weeks`}
            </option>
          ))}
          <option value="custom">Custom dates</option>
        </select>
      </label>
      <label className={labelClass}>
        From
        <input
          type="date"
          className={selectClass}
          value={value.from}
          max={value.to}
          onChange={(e) => e.target.value && onChange({ ...value, from: e.target.value })}
        />
      </label>
      <label className={labelClass}>
        To (report date)
        <input
          type="date"
          className={selectClass}
          value={value.to}
          min={value.from}
          max={today}
          onChange={(e) => e.target.value && onChange({ ...value, to: e.target.value })}
        />
      </label>
      {!isDefault && (
        <button
          className="mb-0.5 inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-medium text-accent hover:bg-accent-soft"
          onClick={() => onChange({ propertyId: null, from: rangeStart(today, DEFAULT_WEEKS), to: today })}
        >
          <RotateCcw className="size-4" aria-hidden /> Reset
        </button>
      )}
      <p className="ml-auto self-center text-xs text-ink-2">
        {fmtRange(value.from, value.to)} · weeks run Monday–Sunday, Sydney time
      </p>
    </div>
  )
}
