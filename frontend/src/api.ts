import { useCallback, useEffect, useState } from 'react'
import type {
  CollectionRun,
  CollectionSummary,
  ImportPreview,
  Page,
  Property,
  PropertyAnalytics,
  Review,
  SourceStatus,
  Summary,
  Topics,
  Trend,
} from './types'

const BASE = (import.meta.env.VITE_API_URL ?? '') + '/api'

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export type Params = Record<string, string | number | boolean | null | undefined>

function query(params: Params = {}): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== null && v !== undefined && v !== '') q.set(k, String(v))
  }
  const s = q.toString()
  return s ? `?${s}` : ''
}

const FRIENDLY: Record<number, string> = {
  0: 'Cannot reach the server. Please check your connection and try again.',
  409: 'Another import is in progress. Please wait a moment and try again.',
  500: 'Something went wrong on the server. Please try again.',
  503: 'The review database is temporarily unavailable. Please try again shortly.',
}

async function request<T>(path: string, init?: RequestInit, signal?: AbortSignal): Promise<T> {
  let res: Response
  try {
    res = await fetch(BASE + path, { ...init, signal })
  } catch (err) {
    if ((err as Error).name === 'AbortError') throw err
    throw new ApiError(0, 'network_error', FRIENDLY[0])
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const e = body?.error
    const message = res.status >= 500 || res.status === 409 ? (FRIENDLY[res.status] ?? FRIENDLY[500]) : e?.message
    throw new ApiError(res.status, e?.code ?? 'http_error', message ?? `Request failed (${res.status}).`)
  }
  return body as T
}

function upload<T>(path: string, file: File, propertyId: number | null): Promise<T> {
  const form = new FormData()
  form.append('file', file)
  if (propertyId !== null) form.append('property_id', String(propertyId))
  return request<T>(path, { method: 'POST', body: form })
}

export const api = {
  properties: (s?: AbortSignal) => request<Property[]>('/properties', undefined, s),
  summary: (p: Params, s?: AbortSignal) => request<Summary>('/dashboard/summary' + query(p), undefined, s),
  propertyAnalytics: (p: Params, s?: AbortSignal) =>
    request<PropertyAnalytics>('/analytics/properties' + query(p), undefined, s),
  trends: (p: Params, s?: AbortSignal) => request<Trend>('/analytics/trends' + query(p), undefined, s),
  topics: (p: Params, s?: AbortSignal) => request<Topics>('/analytics/topics' + query(p), undefined, s),
  reviews: (p: Params, s?: AbortSignal) => request<Page<Review>>('/reviews' + query(p), undefined, s),
  collectionSummary: (s?: AbortSignal) => request<CollectionSummary>('/collection/summary', undefined, s),
  runs: (p: Params, s?: AbortSignal) => request<Page<CollectionRun>>('/collection/runs' + query(p), undefined, s),
  sources: (s?: AbortSignal) => request<SourceStatus[]>('/collection/sources', undefined, s),
  previewImport: (file: File, propertyId: number | null) =>
    upload<ImportPreview>('/reviews/import/preview', file, propertyId),
  importFile: (file: File, propertyId: number | null) => upload<CollectionRun>('/reviews/import', file, propertyId),
}

export interface AsyncState<T> {
  data: T | null
  error: ApiError | null
  loading: boolean
  reload: () => void
}

/**
 * Fetch on mount and whenever `key` changes; cancels stale requests.
 * Previous data stays visible while a new request is loading.
 */
export function useApi<T>(fetcher: (signal: AbortSignal) => Promise<T>, key: string): AsyncState<T> {
  const [nonce, setNonce] = useState(0)
  const requestKey = `${key}#${nonce}`
  const [state, setState] = useState<{ key: string | null; data: T | null; error: ApiError | null }>({
    key: null,
    data: null,
    error: null,
  })

  useEffect(() => {
    const controller = new AbortController()
    fetcher(controller.signal)
      .then((data) => setState({ key: requestKey, data, error: null }))
      .catch((e: Error) => {
        if (e.name === 'AbortError') return
        const error = e instanceof ApiError ? e : new ApiError(0, 'error', e.message)
        setState((s) => ({ key: requestKey, data: s.data, error }))
      })
    return () => controller.abort()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey])

  const reload = useCallback(() => setNonce((n) => n + 1), [])
  const settled = state.key === requestKey
  return { data: state.data, error: settled ? state.error : null, loading: !settled, reload }
}
