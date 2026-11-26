import {
  Activity,
  Building2,
  DatabaseZap,
  Hotel,
  LayoutDashboard,
  Lightbulb,
  Menu,
  MessageSquareText,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { api, useApi } from './api'
import { ErrorMessage, Loading } from './components/ui'
import { Collection } from './pages/Collection'
import { DataManagement } from './pages/DataManagement'
import { Insights } from './pages/Insights'
import { Overview } from './pages/Overview'
import { Properties } from './pages/Properties'
import { Reviews } from './pages/Reviews'
import { filtersFrom, href, type GlobalFilters, type PageKey, useRoute, withFilters } from './routing'

const NAV: { page: PageKey; label: string; icon: typeof LayoutDashboard; section: 'analyse' | 'data' }[] = [
  { page: 'overview', label: 'Operations overview', icon: LayoutDashboard, section: 'analyse' },
  { page: 'properties', label: 'Property performance', icon: Building2, section: 'analyse' },
  { page: 'reviews', label: 'Guest reviews', icon: MessageSquareText, section: 'analyse' },
  { page: 'insights', label: 'Review insights', icon: Lightbulb, section: 'analyse' },
  { page: 'collection', label: 'Collection status', icon: Activity, section: 'data' },
  { page: 'data', label: 'Data management', icon: DatabaseZap, section: 'data' },
]

const FILTER_KEYS = ['property', 'from', 'to']

export default function App() {
  const { page, params, navigate } = useRoute()
  const [menuOpen, setMenuOpen] = useState(false)
  const [dataVersion, setDataVersion] = useState(0)
  const properties = useApi((s) => api.properties(s), `properties-${dataVersion}`)
  const topicLabels = useApi((s) => api.topics({}, s), `topic-labels-${dataVersion}`)
  const filters = filtersFrom(params)

  // Only the shared filters travel between pages; page-specific ones (search, page number…) stay behind.
  const sharedParams = () => {
    const p = new URLSearchParams()
    for (const k of FILTER_KEYS) {
      const v = params.get(k)
      if (v) p.set(k, v)
    }
    return p
  }

  const setFilters = (f: GlobalFilters) => {
    const next = withFilters(params, f)
    next.delete('page')
    navigate(page, next, false)
  }

  const openReviews = (extra: Record<string, string>) => {
    const next = withFilters(new URLSearchParams(), filters)
    for (const [k, v] of Object.entries(extra)) next.set(k, v)
    navigate('reviews', next)
  }

  const patchParams = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v === null || v === '') next.delete(k)
      else next.set(k, v)
    }
    navigate(page, next, 'page' in patch && patch.page !== null)
  }

  const nav = (
    <nav aria-label="Main" className="space-y-6">
      {(['analyse', 'data'] as const).map((section) => (
        <div key={section}>
          <p className="mb-2 px-3 text-xs font-medium uppercase tracking-wider text-white/50">
            {section === 'analyse' ? 'Analyse' : 'Review data'}
          </p>
          <ul className="space-y-1">
            {NAV.filter((n) => n.section === section).map(({ page: p, label, icon: Icon }) => (
              <li key={p}>
                <a
                  href={href(p, sharedParams())}
                  onClick={() => setMenuOpen(false)}
                  aria-current={page === p ? 'page' : undefined}
                  className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    page === p ? 'bg-white/15 text-white' : 'text-white/75 hover:bg-white/10 hover:text-white'
                  }`}
                >
                  <Icon className="size-4" aria-hidden /> {label}
                </a>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )

  const brand = (
    <div className="flex items-center gap-2.5">
      <span className="rounded-lg bg-white/15 p-1.5">
        <Hotel className="size-5 text-white" aria-hidden />
      </span>
      <div>
        <p className="text-sm font-semibold leading-tight text-white">Azzurro Hotels</p>
        <p className="text-xs leading-tight text-white/60">Review Insights</p>
      </div>
    </div>
  )

  let content
  if (properties.error) {
    content = <ErrorMessage error={properties.error} onRetry={properties.reload} />
  } else if (!properties.data) {
    content = <Loading />
  } else {
    const common = { properties: properties.data, filters, onFiltersChange: setFilters, openReviews }
    content =
      page === 'overview' ? (
        <Overview {...common} />
      ) : page === 'properties' ? (
        <Properties {...common} />
      ) : page === 'reviews' ? (
        <Reviews
          properties={properties.data}
          filters={filters}
          onFiltersChange={setFilters}
          params={params}
          onParamsChange={patchParams}
          topicOptions={topicLabels.data?.topics.map(({ topic, label }) => ({ topic, label })) ?? []}
        />
      ) : page === 'insights' ? (
        <Insights {...common} />
      ) : page === 'collection' ? (
        <Collection properties={properties.data} />
      ) : (
        <DataManagement properties={properties.data} onImported={() => setDataVersion((v) => v + 1)} />
      )
  }

  return (
    <div className="min-h-screen lg:flex">
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col gap-8 bg-brand px-4 py-6 lg:flex">
        {brand}
        {nav}
        <p className="mt-auto px-3 text-xs text-white/50">Reporting time zone: Australia/Sydney</p>
      </aside>

      {/* Mobile top bar + drawer */}
      <header className="sticky top-0 z-20 flex items-center justify-between bg-brand px-4 py-3 lg:hidden">
        {brand}
        <button
          className="rounded-lg p-2 text-white hover:bg-white/10"
          onClick={() => setMenuOpen((o) => !o)}
          aria-expanded={menuOpen}
          aria-label={menuOpen ? 'Close menu' : 'Open menu'}
        >
          {menuOpen ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </header>
      {menuOpen && (
        <div className="fixed inset-x-0 top-14 z-10 bg-brand px-4 pb-6 pt-2 shadow-lg lg:hidden">{nav}</div>
      )}

      <main className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
        <div className="mx-auto max-w-[1400px]">{content}</div>
      </main>
    </div>
  )
}
