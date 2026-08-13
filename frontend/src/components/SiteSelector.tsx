/**
 * Yerleşke Seçici
 * ================
 *
 * Global filtre. Seçim değiştiğinde sayfalar kendi verilerini yeniden çeker
 * (her sayfa `selectedSiteId`'e abone). "Tüm Yerleşkeler" seçeneği, birleşik
 * görünüm için `null` değerine karşılık gelir.
 */

import { Building2 } from 'lucide-react'
import { useCatalogStore } from '../store/useCatalogStore'

export function SiteSelector({ compact = false }: { compact?: boolean }) {
  const sites = useCatalogStore((state) => state.sites)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)
  const setSelectedSite = useCatalogStore((state) => state.setSelectedSite)

  if (sites.length === 0) return null

  return (
    <label
      className={`flex items-center gap-2 ${
        compact ? '' : 'rounded-lg bg-white/10 px-3 py-1.5 ring-1 ring-white/15'
      }`}
    >
      <Building2
        className={`size-4 shrink-0 ${compact ? 'text-slate-400' : 'text-white/70'}`}
        aria-hidden="true"
      />
      <span className="sr-only">Yerleşke seçin</span>
      <select
        value={selectedSiteId ?? ''}
        onChange={(event) =>
          setSelectedSite(event.target.value === '' ? null : Number(event.target.value))
        }
        className={
          compact
            ? 'cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700'
            : 'cursor-pointer border-0 bg-transparent py-0 pr-6 pl-0 text-xs font-medium text-white focus:ring-0'
        }
      >
        <option value="" className="text-slate-900">
          Tüm Yerleşkeler
        </option>
        {sites.map((site) => (
          <option key={site.id} value={site.id} className="text-slate-900">
            {site.name}
          </option>
        ))}
      </select>
    </label>
  )
}
