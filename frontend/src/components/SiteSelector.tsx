/**
 * Yerleşke Seçici
 * ================
 *
 * Global filtre. Seçim değiştiğinde sayfalar kendi verilerini yeniden çeker
 * (her sayfa `selectedSiteId`'e abone). "Tüm Yerleşkeler" seçeneği, birleşik
 * görünüm için `null` değerine karşılık gelir.
 *
 * **Kapsam kilidi.** Yerleşke yöneticisi ve saha kullanıcısı yalnızca kendi
 * yerleşkelerini görebilir. Onlar için seçici bir açılır liste değil, sabit
 * bir etiket olarak gösterilir. Bu bir güvenlik önlemi değildir — sunucu
 * zaten başka bir yerleşke istendiğinde 403 döner; amaç, seçilemeyecek
 * seçenekleri sunmamaktır.
 *
 * Kilitli kullanıcı için depodaki seçim de kendi yerleşkesine sabitlenir:
 * aksi halde `localStorage`'da kalmış eski bir seçim (başka bir hesapla
 * girilmiş olabilir) her istekte 403 üretirdi.
 */

import { useEffect } from 'react'
import { Building2, Lock } from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { useCatalogStore } from '../store/useCatalogStore'

export function SiteSelector({ compact = false }: { compact?: boolean }) {
  const sites = useCatalogStore((state) => state.sites)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)
  const setSelectedSite = useCatalogStore((state) => state.setSelectedSite)

  const user = useAuthStore((state) => state.user)
  const locked = Boolean(user?.is_site_scoped)

  // Kilitli kullanıcının seçimini kendi yerleşkesine sabitle.
  useEffect(() => {
    if (locked && user?.site_id != null && selectedSiteId !== user.site_id) {
      setSelectedSite(user.site_id)
    }
  }, [locked, user?.site_id, selectedSiteId, setSelectedSite])

  if (locked) {
    return (
      <span
        title="Yalnızca kendi yerleşkenizin verilerini görebilirsiniz."
        className={`flex items-center gap-2 ${
          compact
            ? 'text-xs font-medium text-slate-600'
            : 'rounded-lg bg-white/10 px-3 py-1.5 text-xs font-medium text-white ring-1 ring-white/15'
        }`}
      >
        <Building2
          className={`size-4 shrink-0 ${compact ? 'text-slate-400' : 'text-white/70'}`}
          aria-hidden="true"
        />
        {user?.site_name ?? 'Yerleşke atanmamış'}
        <Lock
          className={`size-3 shrink-0 ${compact ? 'text-slate-300' : 'text-white/50'}`}
          aria-hidden="true"
        />
      </span>
    )
  }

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
            {/* Girinti, üç seviyeli birim hiyerarşisini görünür kılar. */}
            {'  '.repeat(site.depth)}
            {site.depth > 0 ? '└ ' : ''}
            {site.name}
          </option>
        ))}
      </select>
    </label>
  )
}
