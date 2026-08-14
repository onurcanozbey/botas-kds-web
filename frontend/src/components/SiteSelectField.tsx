/**
 * Yerleşke Seçici (form alanı)
 * ==============================
 *
 * Düz bir liste. Bir dönem birimler ağaç halinde girintili gösteriliyordu;
 * hiyerarşi kaldırılınca girinti de gitti. Birimler yine kurum şemasındaki
 * sırayla gelir (merkez → saha → ortaklıklar), çünkü sıralamayı sunucu
 * yapıyor.
 *
 * Ad yanında konum da gösterilir: "Doğal Gaz İletim IV. Bölge Müdürlüğü"
 * ile "Erzurum İşletme Müdürlüğü" gibi ikisi de Erzurum'da olan birimler
 * yalnızca adla ayırt edilemiyordu.
 */

import type { Site } from '../types'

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
          {site.name}
          {site.location ? ` (${site.location})` : ''}
        </option>
      ))}
    </select>
  )
}
