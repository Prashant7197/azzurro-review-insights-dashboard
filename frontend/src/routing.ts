import { useCallback, useEffect, useState } from 'react'
import { rangeStart, sydneyToday } from './format'

/** Pages and their URL fragments: #/overview?property=1&from=2026-09-01&to=2026-11-27 */
export const PAGES = ['overview', 'properties', 'reviews', 'insights', 'collection', 'data'] as const
export type PageKey = (typeof PAGES)[number]

export const DEFAULT_WEEKS = 12

/** Filters shared by every analytics page and kept in the URL so they survive navigation. */
export interface GlobalFilters {
  propertyId: number | null
  from: string
  to: string
}

export interface Route {
  page: PageKey
  params: URLSearchParams
}

function parse(): Route {
  const [path, qs = ''] = window.location.hash.replace(/^#\/?/, '').split('?')
  const page = (PAGES as readonly string[]).includes(path) ? (path as PageKey) : 'overview'
  return { page, params: new URLSearchParams(qs) }
}

const ISO = /^\d{4}-\d{2}-\d{2}$/

export function filtersFrom(params: URLSearchParams): GlobalFilters {
  const today = sydneyToday()
  const rawTo = params.get('to')
  const to = rawTo && ISO.test(rawTo) && rawTo <= today ? rawTo : today
  const rawFrom = params.get('from')
  const from = rawFrom && ISO.test(rawFrom) && rawFrom <= to ? rawFrom : rangeStart(to, DEFAULT_WEEKS)
  const property = Number(params.get('property'))
  return { propertyId: Number.isInteger(property) && property > 0 ? property : null, from, to }
}

export function withFilters(params: URLSearchParams, f: GlobalFilters): URLSearchParams {
  const next = new URLSearchParams(params)
  if (f.propertyId) next.set('property', String(f.propertyId))
  else next.delete('property')
  next.set('from', f.from)
  next.set('to', f.to)
  return next
}

export function href(page: PageKey, params?: URLSearchParams): string {
  const qs = params?.toString()
  return `#/${page}${qs ? `?${qs}` : ''}`
}

export function useRoute() {
  const [route, setRoute] = useState<Route>(parse)

  useEffect(() => {
    const onHash = () => setRoute(parse())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const navigate = useCallback((page: PageKey, params: URLSearchParams, scroll = true) => {
    const next = href(page, params)
    if (window.location.hash !== next) window.location.hash = next
    if (scroll) window.scrollTo({ top: 0 })
  }, [])

  return { ...route, navigate }
}
