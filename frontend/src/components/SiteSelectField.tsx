/**
 * Hiyerarşik Yerleşke Seçici (form alanı)
 * =========================================
 *
 * BOTAŞ birim yapısı üç seviyeli: Genel Müdürlük → Bölge Müdürlüğü →
 * İşletme Müdürlüğü / Terminal. Düz bir açılır liste bu ilişkiyi gizler;
 * kullanıcı "Dörtyol" ile "Ceyhan"ın aynı bölgeye bağlı olduğunu göremez.
 *
 * `<select>` içinde girinti için `depth` kadar boşluk kullanılır. Tarayıcı
 * `<option>` içinde CSS padding'i güvenilir biçimde uygulamadığından
 * (özellikle Windows'ta) tipografik boşluk karakteri tercih edildi.
 *
 * `<optgroup>` kullanılmadı: üst birimler yalnızca gruplama başlığı değil,
 * kendileri de seçilebilir yerleşkeler (Genel Müdürlüğün de stoğu var).
 */

import type { Site } from '../types'

/** Girinti için kırılmaz boşluk — normal boşluk HTML'de sadeleştirilir. */
const INDENT = '   '

interface SiteSelectFieldProps {
  sites: Site[]
  value: number | null
  onChange: (siteId: number | null) => void
  /** null seçeneğinin etiketi; verilmezse null seçilemez. */
  allOptionLabel?: string
  id?: string
  disabled?: boolean
  className?: string
}

export function SiteSelectField({
  sites,
  value,
  onChange,
  allOptionLabel,
  id,
  disabled = false,
  className = '',
}: SiteSelectFieldProps) {
  return (
    <select
      id={id}
      value={value ?? ''}
      disabled={disabled}
      onChange={(event) =>
        onChange(event.target.value === '' ? null : Number(event.target.value))
      }
      className={`w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-500 ${className}`}
    >
      {allOptionLabel !== undefined ? (
        <option value="">{allOptionLabel}</option>
      ) : (
        // Seçim zorunluysa boş bir yer tutucu bırakılır; tarayıcı
        // `required` denetimini bu değere göre yapar.
        <option value="" disabled>
          Yerleşke seçiniz…
        </option>
      )}
      {sites.map((site) => (
        <option key={site.id} value={site.id}>
          {INDENT.repeat(site.depth)}
          {site.depth > 0 ? '└ ' : ''}
          {site.name}
          {site.location ? ` (${site.location})` : ''}
        </option>
      ))}
    </select>
  )
}
