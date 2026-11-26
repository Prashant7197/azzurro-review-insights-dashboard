import {
  Bot,
  CheckCircle2,
  CircleSlash,
  Copy,
  FileUp,
  FlaskConical,
  Loader2,
  Lock,
  PlusCircle,
  Rows3,
  XCircle,
} from 'lucide-react'
import { useState } from 'react'
import { api, useApi } from '../api'
import {
  Async,
  Card,
  Empty,
  PageHeader,
  Pagination,
  StatTile,
  labelClass,
  selectClass,
  tableClass,
  tdClass,
  thClass,
} from '../components/ui'
import { fieldLabel, fmtCount, fmtTimestamp, friendlyMessage, plural } from '../format'
import type { CollectionRun, Origin, Property, SourceStatus } from '../types'

const SOURCE_NAMES: Record<string, string> = {
  csv: 'CSV file upload',
  json: 'JSON file upload',
  synthetic: 'Demo data generator',
  booking_api: 'Booking.com connection',
  playwright: 'Automatic website collection',
}

/** Plain-language status for each source — no configuration details for operations staff. */
const SOURCE_STATUS: Record<string, { on: string; off: string }> = {
  csv: { on: 'Ready. Upload files on the Data management page.', off: 'Unavailable.' },
  json: { on: 'Ready. Upload files on the Data management page.', off: 'Unavailable.' },
  synthetic: { on: 'Generates labelled sample reviews for demonstrations only.', off: 'Unavailable.' },
  booking_api: {
    on: 'Connected.',
    off: 'Not connected. Requires Booking.com partner approval and access credentials.',
  },
  playwright: {
    on: 'Authorised.',
    off: 'Switched off. Booking.com does not permit automated collection without written permission.',
  },
}

const ORIGINS: Record<Origin, { label: string; icon: typeof FileUp; badge: string }> = {
  file_import: { label: 'File import', icon: FileUp, badge: 'bg-accent-soft text-accent' },
  automatic: { label: 'Automatic collection', icon: Bot, badge: 'bg-[#efeafd] text-[#4a33a8]' },
  demo: { label: 'Demo data', icon: FlaskConical, badge: 'bg-warn-bg text-warn-ink' },
}

const STATUS: Record<CollectionRun['status'], { label: string; icon: typeof CheckCircle2; color: string }> = {
  succeeded: { label: 'Completed', icon: CheckCircle2, color: 'text-good' },
  partial: { label: 'Completed with problems', icon: CheckCircle2, color: 'text-warn-ink' },
  failed: { label: 'Failed', icon: XCircle, color: 'text-bad' },
  rejected: { label: 'Blocked — not authorised', icon: CircleSlash, color: 'text-bad' },
  running: { label: 'In progress', icon: Loader2, color: 'text-ink-2' },
}

export function OriginBadge({ origin }: { origin: Origin }) {
  const o = ORIGINS[origin]
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${o.badge}`}>
      <o.icon className="size-3" aria-hidden /> {o.label}
    </span>
  )
}

function lastRunText(run: CollectionRun | null, never: string) {
  if (!run) return never
  return `${fmtTimestamp(run.finished_at ?? run.started_at)}`
}

function SourceList({ sources }: { sources: SourceStatus[] }) {
  return (
    <ul className="divide-y divide-line">
      {sources.map((s) => (
        <li key={s.source} className="flex gap-3 py-3 first:pt-0 last:pb-0">
          {s.enabled ? (
            <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-good" aria-label="Available" />
          ) : (
            <Lock className="mt-0.5 size-5 shrink-0 text-ink-2" aria-label="Not authorised" />
          )}
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-ink">
              {SOURCE_NAMES[s.source] ?? s.source}
              <OriginBadge origin={s.origin} />
              <span
                className={`rounded-full px-2 py-0.5 text-xs ${s.enabled ? 'bg-good-bg text-good' : 'bg-muted text-ink-2'}`}
              >
                {s.enabled ? 'Available' : 'Not authorised'}
              </span>
            </p>
            <p className="mt-0.5 text-sm text-ink-2">{SOURCE_STATUS[s.source]?.[s.enabled ? 'on' : 'off']}</p>
          </div>
        </li>
      ))}
    </ul>
  )
}

export function RunProblems({ run }: { run: CollectionRun }) {
  if (run.status === 'rejected') {
    return <p className="text-sm text-ink-2">{SOURCE_STATUS[run.source]?.off ?? 'This source is not authorised.'}</p>
  }
  if (!run.errors.length) return null
  return (
    <ul className="list-disc space-y-0.5 pl-5 text-sm text-ink-2">
      {run.errors.slice(0, 10).map((e, i) => (
        <li key={i}>
          {e.row ? `Row ${e.row}` : 'File'}
          {e.field ? ` · ${fieldLabel(e.field)}` : ''}: {friendlyMessage(e.message)}
        </li>
      ))}
      {run.errors.length > 10 && <li>…and {run.errors.length - 10} more</li>}
    </ul>
  )
}

export function Collection({ properties }: { properties: Property[] }) {
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState('')
  const summary = useApi((s) => api.collectionSummary(s), 'collection-summary')
  const sources = useApi((s) => api.sources(s), 'sources')
  const runs = useApi((s) => api.runs({ page, page_size: 15, status }, s), `runs-${page}-${status}`)
  const propertyName = (id: number | null) => (id ? (properties.find((p) => p.id === id)?.name ?? '—') : 'Named in each row')

  return (
    <div className="space-y-6">
      <PageHeader
        title="Collection status"
        description="Where our review data comes from, what was imported, and whether automatic collection is authorised."
      />

      <Async state={summary}>
        {(s) => (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
              <StatTile label="Last successful import" value={<span className="text-lg">{lastRunText(s.last_successful_import, 'Never')}</span>} icon={<FileUp className="size-4" aria-hidden />}>
                {s.last_successful_import
                  ? `${s.last_successful_import.file_name ?? 'File'} · ${plural(s.last_successful_import.inserted, 'new review')}`
                  : 'No files imported yet'}
              </StatTile>
              <StatTile
                label="Last automatic collection"
                value={<span className="text-lg">{lastRunText(s.last_successful_collection, 'Never')}</span>}
                icon={<Bot className="size-4" aria-hidden />}
              >
                {s.last_successful_collection ? SOURCE_NAMES[s.last_successful_collection.source] : 'Automatic collection is not authorised'}
              </StatTile>
              <StatTile label="Records received" value={fmtCount(s.totals.records_received)} icon={<Rows3 className="size-4" aria-hidden />}>
                Across {plural(s.totals.runs, 'import or collection', 'imports and collections')}
              </StatTile>
              <StatTile label="New reviews added" value={fmtCount(s.totals.inserted)} icon={<PlusCircle className="size-4 text-good" aria-hidden />}>
                {fmtCount(s.totals.updated)} existing reviews updated
              </StatTile>
              <StatTile label="Duplicates skipped" value={fmtCount(s.totals.duplicates)} icon={<Copy className="size-4" aria-hidden />}>
                Already in the database
              </StatTile>
              <StatTile label="Failed records" value={fmtCount(s.totals.failed)} icon={<XCircle className="size-4 text-bad" aria-hidden />}>
                Rows that could not be read
              </StatTile>
            </div>

            <Card title="Reviews in the database by origin" description={`${plural(s.total_reviews, 'review')} in total`}>
              <div className="grid gap-3 sm:grid-cols-3">
                {(Object.keys(ORIGINS) as Origin[]).map((o) => {
                  const Icon = ORIGINS[o].icon
                  return (
                    <div key={o} className="flex items-center gap-3 rounded-xl border border-line p-3">
                      <span className={`rounded-lg p-2 ${ORIGINS[o].badge}`}>
                        <Icon className="size-5" aria-hidden />
                      </span>
                      <div>
                        <p className="text-sm text-ink-2">{ORIGINS[o].label}</p>
                        <p className="text-xl font-semibold text-ink tabular">{fmtCount(s.reviews_by_origin[o])}</p>
                      </div>
                    </div>
                  )
                })}
              </div>
            </Card>
          </div>
        )}
      </Async>

      <Card title="Collector authorisation" description="Which review sources are allowed to run.">
        <Async state={sources}>{(d) => <SourceList sources={d} />}</Async>
      </Card>

      <Card
        title="Collection history"
        description="Every import or collection attempt, newest first."
        actions={
          <label className={labelClass}>
            Status
            <select
              className={selectClass}
              value={status}
              onChange={(e) => {
                setStatus(e.target.value)
                setPage(1)
              }}
            >
              <option value="">All</option>
              {Object.entries(STATUS).map(([k, v]) => (
                <option key={k} value={k}>
                  {v.label}
                </option>
              ))}
            </select>
          </label>
        }
      >
        <Async state={runs}>
          {(d) =>
            d.items.length === 0 ? (
              <Empty title={status ? 'No runs with this status' : 'Nothing has been imported yet'}>
                Upload a review file on the Data management page.
              </Empty>
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className={tableClass}>
                    <thead>
                      <tr>
                        <th className={thClass}>When</th>
                        <th className={thClass}>Origin</th>
                        <th className={thClass}>Source</th>
                        <th className={thClass}>Property</th>
                        <th className={thClass}>Result</th>
                        <th className={`${thClass} text-right`}>Rows</th>
                        <th className={`${thClass} text-right`}>New</th>
                        <th className={`${thClass} text-right`}>Updated</th>
                        <th className={`${thClass} text-right`}>Duplicates</th>
                        <th className={`${thClass} text-right`}>Failed</th>
                      </tr>
                    </thead>
                    <tbody>
                      {d.items.map((r) => {
                        const st = STATUS[r.status]
                        return (
                          <tr key={r.id} className="align-top">
                            <td className={`${tdClass} whitespace-nowrap`}>{fmtTimestamp(r.started_at)}</td>
                            <td className={tdClass}>
                              <OriginBadge origin={r.origin} />
                            </td>
                            <td className={tdClass}>
                              {SOURCE_NAMES[r.source] ?? r.source}
                              {r.file_name && <span className="block text-xs text-ink-2">{r.file_name}</span>}
                            </td>
                            <td className={tdClass}>{propertyName(r.property_id)}</td>
                            <td className={tdClass}>
                              <span className={`inline-flex items-center gap-1 ${st.color}`}>
                                <st.icon className="size-4 shrink-0" aria-hidden /> {st.label}
                              </span>
                              {r.errors.length > 0 && (
                                <details className="mt-1">
                                  <summary className="cursor-pointer text-xs text-ink-2 hover:text-ink">
                                    Show {plural(r.errors.length, 'problem')}
                                  </summary>
                                  <div className="mt-1 max-w-md">
                                    <RunProblems run={r} />
                                  </div>
                                </details>
                              )}
                            </td>
                            <td className={`${tdClass} text-right`}>{r.records_received}</td>
                            <td className={`${tdClass} text-right`}>{r.inserted}</td>
                            <td className={`${tdClass} text-right`}>{r.updated}</td>
                            <td className={`${tdClass} text-right`}>{r.duplicates}</td>
                            <td className={`${tdClass} text-right`}>{r.failed}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
                <Pagination page={d.page} pageSize={d.page_size} total={d.total} onPage={setPage} />
              </>
            )
          }
        </Async>
      </Card>
    </div>
  )
}
