import { CheckCircle2, Download, FileSearch, FileUp, Loader2, RefreshCw, Upload, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { api, ApiError } from '../api'
import {
  Card,
  ErrorMessage,
  PageHeader,
  StatTile,
  buttonClass,
  labelClass,
  secondaryButtonClass,
  selectClass,
  tableClass,
  tdClass,
  thClass,
} from '../components/ui'
import { fieldLabel, fmtCount, fmtDate, fmtScore, friendlyMessage, plural } from '../format'
import { href } from '../routing'
import type { CollectionRun, ImportPreview, PreviewStatus, Property } from '../types'
import { RunProblems } from './Collection'

const TEMPLATE_COLUMNS = [
  'review_date', 'score', 'property', 'external_id', 'title', 'liked_text', 'disliked_text',
  'reviewer_name', 'reviewer_country', 'traveler_type', 'room_type', 'language',
]

const STATUS: Record<PreviewStatus, { label: string; badge: string; note: string }> = {
  new: { label: 'New', badge: 'bg-good-bg text-good', note: 'will be added' },
  update: { label: 'Update', badge: 'bg-accent-soft text-accent', note: 'will update an existing review' },
  duplicate: { label: 'Duplicate', badge: 'bg-muted text-ink-2', note: 'already in the database or repeated in the file — skipped' },
  invalid: { label: 'Problem', badge: 'bg-bad-bg text-bad', note: 'cannot be imported — skipped' },
}

function downloadTemplate() {
  const blob = new Blob([TEMPLATE_COLUMNS.join(',') + '\n'], { type: 'text/csv' })
  const url = URL.createObjectURL(blob)
  const a = Object.assign(document.createElement('a'), { href: url, download: 'review-import-template.csv' })
  a.click()
  URL.revokeObjectURL(url)
}

function PreviewTable({ preview }: { preview: ImportPreview }) {
  const [filter, setFilter] = useState<PreviewStatus | ''>('')
  const counts: Record<PreviewStatus, number> = {
    new: preview.new, update: preview.updates, duplicate: preview.duplicates, invalid: preview.invalid,
  }
  const rows = preview.rows.filter((r) => !filter || r.status === filter)

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Show rows">
        <button
          onClick={() => setFilter('')}
          aria-pressed={!filter}
          className={`rounded-full px-3 py-1 text-sm ${!filter ? 'bg-ink text-white' : 'bg-muted text-ink-2 hover:text-ink'}`}
        >
          All rows ({fmtCount(preview.total_rows)})
        </button>
        {(Object.keys(STATUS) as PreviewStatus[]).map((k) => (
          <button
            key={k}
            onClick={() => setFilter(k)}
            disabled={!counts[k]}
            aria-pressed={filter === k}
            className={`rounded-full px-3 py-1 text-sm disabled:opacity-40 ${filter === k ? 'bg-ink text-white' : 'bg-muted text-ink-2 hover:text-ink'}`}
          >
            {STATUS[k].label} ({fmtCount(counts[k])})
          </button>
        ))}
      </div>
      <div className="max-h-[480px] overflow-auto rounded-xl border border-line">
        <table className={tableClass}>
          <thead className="sticky top-0 bg-surface">
            <tr>
              <th className={thClass}>Row</th>
              <th className={thClass}>Result</th>
              <th className={thClass}>Property</th>
              <th className={thClass}>Date</th>
              <th className={`${thClass} text-right`}>Rating</th>
              <th className={thClass}>Review</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.row} className="align-top">
                <td className={`${tdClass} text-ink-2`}>{r.row}</td>
                <td className={tdClass}>
                  <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${STATUS[r.status].badge}`}>
                    {STATUS[r.status].label}
                  </span>
                </td>
                {r.status === 'invalid' ? (
                  <td className={tdClass} colSpan={4}>
                    <ul className="space-y-0.5 text-sm text-bad">
                      {r.errors.map((e, i) => (
                        <li key={i}>
                          <span className="font-medium">{fieldLabel(e.field)}:</span> {friendlyMessage(e.message)}
                        </li>
                      ))}
                    </ul>
                  </td>
                ) : (
                  <>
                    <td className={`${tdClass} whitespace-nowrap`}>{r.property_name}</td>
                    <td className={`${tdClass} whitespace-nowrap`}>{r.review_date && fmtDate(r.review_date)}</td>
                    <td className={`${tdClass} text-right`}>{r.score != null && fmtScore(r.score)}</td>
                    <td className={`${tdClass} max-w-md`}>
                      <span className="line-clamp-2 text-ink">
                        {[r.title, r.liked_text, r.disliked_text].filter(Boolean).join(' · ') || (
                          <span className="italic text-ink-2">Rating only</span>
                        )}
                      </span>
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {preview.truncated && (
        <p className="text-xs text-ink-2">
          Showing the first {fmtCount(preview.rows.length)} of {fmtCount(preview.total_rows)} rows. The counts above
          cover the whole file.
        </p>
      )}
    </div>
  )
}

export function DataManagement({ properties, onImported }: { properties: Property[]; onImported: () => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [propertyId, setPropertyId] = useState<number | null>(null)
  const [busy, setBusy] = useState<'preview' | 'import' | null>(null)
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [result, setResult] = useState<CollectionRun | null>(null)
  const [error, setError] = useState<ApiError | null>(null)

  const reset = (nextFile: File | null = null) => {
    setFile(nextFile)
    setPreview(null)
    setError(null)
    setResult(null)
    if (!nextFile && input.current) input.current.value = ''
  }

  async function run<T>(kind: 'preview' | 'import', action: () => Promise<T>): Promise<T | null> {
    setBusy(kind)
    setError(null)
    try {
      return await action()
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError(0, 'error', String(e)))
      return null
    } finally {
      setBusy(null)
    }
  }

  const checkFile = async () => {
    if (!file) return
    setResult(null)
    setPreview(await run('preview', () => api.previewImport(file, propertyId)))
  }

  const importFile = async () => {
    if (!file) return
    const run_ = await run('import', () => api.importFile(file, propertyId))
    if (run_) {
      setResult(run_)
      setPreview(null)
      setFile(null)
      if (input.current) input.current.value = ''
      onImported()
    }
  }

  const importable = preview ? preview.new + preview.updates : 0

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data management"
        description="Import guest reviews exported from Booking.com or another system. Check the file first: nothing is saved until you choose to import."
        actions={
          <button className={secondaryButtonClass} onClick={downloadTemplate}>
            <Download className="size-4" aria-hidden /> Download CSV template
          </button>
        }
      />

      <Card title="1. Choose a file" description="CSV or JSON, up to 10 MB.">
        <div className="space-y-4">
          <label
            className={`flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-4 py-8 text-center transition hover:bg-muted ${
              file ? 'border-accent/50 bg-accent-soft/40' : 'border-line'
            }`}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              const f = e.dataTransfer.files[0]
              if (f) reset(f)
            }}
          >
            <FileUp className="size-7 text-accent" aria-hidden />
            <span className="text-sm text-ink">
              {file ? (
                <>
                  <strong>{file.name}</strong> · {(file.size / 1024).toFixed(1)} KB
                </>
              ) : (
                'Drop a file here, or click to choose one'
              )}
            </span>
            <span className="text-xs text-ink-2">Reviews already in the database are recognised and skipped.</span>
            <input
              ref={input}
              type="file"
              accept=".csv,.json"
              className="sr-only"
              onChange={(e) => reset(e.target.files?.[0] ?? null)}
            />
          </label>

          <div className="flex flex-wrap items-end gap-3">
            <label className={labelClass}>
              Property
              <select
                className={selectClass}
                value={propertyId ?? ''}
                onChange={(e) => {
                  setPropertyId(e.target.value ? Number(e.target.value) : null)
                  setPreview(null)
                }}
              >
                <option value="">Named in the file</option>
                {properties.map((p) => (
                  <option key={p.id} value={p.id}>
                    All rows are for {p.name}
                  </option>
                ))}
              </select>
            </label>
            <button className={buttonClass} disabled={!file || busy !== null} onClick={checkFile}>
              {busy === 'preview' ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <FileSearch className="size-4" aria-hidden />}
              {busy === 'preview' ? 'Checking…' : '2. Check file'}
            </button>
            {file && (
              <button className="mb-0.5 inline-flex items-center gap-1 px-2 py-2 text-sm text-ink-2 hover:text-ink" onClick={() => reset()}>
                <X className="size-4" aria-hidden /> Clear
              </button>
            )}
          </div>

          <details className="text-sm text-ink-2">
            <summary className="cursor-pointer hover:text-ink">What should the file contain?</summary>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              <li>
                <strong className="text-ink">Required:</strong> review date and rating (1 to 10). Each row also needs the
                property — its name or Booking.com link — unless you choose one above.
              </li>
              <li>
                <strong className="text-ink">Recommended:</strong> the review ID from the source, the guest's liked and
                disliked comments, title and country.
              </li>
              <li>Dates in the future and ratings outside 1–10 are rejected and listed so you can correct them.</li>
            </ul>
          </details>
        </div>
      </Card>

      {error && <ErrorMessage error={error} />}

      {preview && (
        <Card title={`3. Review the check results for ${preview.file_name}`} description="Nothing has been saved yet.">
          <div className="space-y-5">
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatTile label="New reviews" value={fmtCount(preview.new)}>
                {STATUS.new.note}
              </StatTile>
              <StatTile label="Updated reviews" value={fmtCount(preview.updates)}>
                {STATUS.update.note}
              </StatTile>
              <StatTile label="Duplicates" value={fmtCount(preview.duplicates)}>
                {STATUS.duplicate.note}
              </StatTile>
              <StatTile label="Rows with problems" value={fmtCount(preview.invalid)}>
                {STATUS.invalid.note}
              </StatTile>
            </div>
            {preview.total_rows > 0 && <PreviewTable preview={preview} />}
            <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
              <button className={buttonClass} disabled={!importable || busy !== null} onClick={importFile}>
                {busy === 'import' ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Upload className="size-4" aria-hidden />}
                {busy === 'import' ? 'Importing…' : importable ? `4. Import ${plural(importable, 'review')}` : 'Nothing new to import'}
              </button>
              <button className={secondaryButtonClass} disabled={busy !== null} onClick={checkFile}>
                <RefreshCw className="size-4" aria-hidden /> Check again
              </button>
              {preview.invalid > 0 && importable > 0 && (
                <p className="text-sm text-ink-2">Rows with problems will be skipped and listed in the import result.</p>
              )}
            </div>
          </div>
        </Card>
      )}

      {result && (
        <Card title="Import result" description={result.file_name ?? undefined}>
          <div className="space-y-4">
            <p className={`flex items-center gap-2 font-medium ${result.status === 'failed' ? 'text-bad' : 'text-good'}`}>
              <CheckCircle2 className="size-5" aria-hidden />
              {result.status === 'failed'
                ? 'The import did not add any reviews.'
                : `${plural(result.inserted, 'new review')} added${result.updated ? ` and ${plural(result.updated, 'review')} updated` : ''}.`}
            </p>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
              <StatTile label="Rows read" value={fmtCount(result.records_received)} />
              <StatTile label="New" value={fmtCount(result.inserted)} />
              <StatTile label="Updated" value={fmtCount(result.updated)} />
              <StatTile label="Duplicates skipped" value={fmtCount(result.duplicates)} />
              <StatTile label="Failed" value={fmtCount(result.failed)} />
            </div>
            <RunProblems run={result} />
            <div className="flex flex-wrap gap-3">
              <a className={buttonClass} href={href('reviews')}>
                Read the reviews
              </a>
              <a className={secondaryButtonClass} href={href('collection')}>
                View collection history
              </a>
            </div>
          </div>
        </Card>
      )}
    </div>
  )
}
