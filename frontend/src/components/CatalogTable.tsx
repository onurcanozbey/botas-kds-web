/**
 * Çok Kategorili Karar Tablosu
 * ==============================
 *
 * İki görünüm sunar:
 *
 * * **Basit görünüm** (varsayılan) — teknik olmayan kullanıcı için:
 *   "stok şu seviyeye (Min) düşünce şu seviyeye (Max) kadar doldur".
 *   Weibull, EOQ, z değeri gibi kavramlar gizlenir.
 * * **Teknik görünüm** — analistler için: beklenen talep, güvenlik stoku,
 *   ROP, servis seviyesi, kullanılan politika motoru.
 *
 * Bu ayrım, aynı hesabı iki farklı okur kitlesine sunma ihtiyacından doğdu:
 * depo sorumlusuna "z = 1,645" göstermek bilgi değil gürültüdür.
 */

import { useMemo, useState } from 'react'
import { ArrowDown, ArrowUp, ArrowUpDown, Info } from 'lucide-react'
import type { ItemDecision } from '../types'
import {
  STATUS_PRESENTATION,
  formatCurrency,
  formatDecimal,
  formatPercent,
} from '../lib/format'
import { ABC_BADGE, POLICY_BADGE, VED_BADGE, VED_DESCRIPTION } from '../lib/labels'
import { StatusBadge } from './ui'
import { useCatalogStore } from '../store/useCatalogStore'

type SortKey =
  | 'display_name'
  | 'category'
  | 'expected_demand_annual'
  | 'min_level'
  | 'max_level'
  | 'current_stock'
  | 'suggested_order_quantity'
  | 'annual_usage_value_try'
  | 'priority'

const STATUS_PRIORITY: Record<string, number> = {
  REORDER: 0,
  WARNING: 1,
  OK: 2,
  UNKNOWN: 3,
}

interface Props {
  decisions: ItemDecision[]
  /** Yerleşke sütunu yalnızca birleşik görünümde anlamlı. */
  showSiteColumn?: boolean
}

export function CatalogTable({ decisions, showSiteColumn = false }: Props) {
  const [simpleView, setSimpleView] = useState(true)
  const [sortKey, setSortKey] = useState<SortKey | null>(null)
  const [descending, setDescending] = useState(true)
  const [categoryFilter, setCategoryFilter] = useState<string>('')

  // Kategori etiketleri backend'den gelir (İnşaat Malzemeleri, Gıda…);
  // kodu alt çizgiden ayırıp göstermek Türkçe karakterleri kaybettiriyordu.
  //
  // DİKKAT: seçici içinde nesne ÜRETİLMEZ. Zustand anlık görüntüleri
  // Object.is ile karşılaştırdığından, her çağrıda yeni bir nesne dönmek
  // "her render'da durum değişti" sanılmasına ve sonsuz döngüye yol açar.
  // Ham diziyi seçip eşlemeyi useMemo içinde kuruyoruz.
  const categoryList = useCatalogStore((state) => state.categories)

  const categoryLabels = useMemo(
    () => Object.fromEntries(categoryList.map((c) => [c.category, c.label])),
    [categoryList],
  )

  const labelFor = (category: string) =>
    categoryLabels[category] ?? category.replace(/_/g, ' ')

  const categories = useMemo(
    () =>
      [...new Set(decisions.map((d) => d.category))].sort((a, b) =>
        (categoryLabels[a] ?? a).localeCompare(categoryLabels[b] ?? b, 'tr'),
      ),
    [decisions, categoryLabels],
  )

  const filtered = useMemo(
    () => (categoryFilter ? decisions.filter((d) => d.category === categoryFilter) : decisions),
    [decisions, categoryFilter],
  )

  const sorted = useMemo(() => {
    const copy = [...filtered]

    if (sortKey === null) {
      // Varsayılan: aciliyet (durum), sonra öncelik, sonra stok açığı.
      return copy.sort((a, b) => {
        const byStatus = STATUS_PRIORITY[a.stock_status] - STATUS_PRIORITY[b.stock_status]
        if (byStatus !== 0) return byStatus
        const byPriority = (a.priority ?? 9) - (b.priority ?? 9)
        if (byPriority !== 0) return byPriority
        return (b.stock_gap ?? -Infinity) - (a.stock_gap ?? -Infinity)
      })
    }

    return copy.sort((a, b) => {
      const left = a[sortKey]
      const right = b[sortKey]
      if (left === null || left === undefined) return 1
      if (right === null || right === undefined) return -1

      const comparison =
        typeof left === 'string' && typeof right === 'string'
          ? left.localeCompare(right, 'tr')
          : Number(left) - Number(right)
      return descending ? -comparison : comparison
    })
  }, [filtered, sortKey, descending])

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setDescending((current) => !current)
    else {
      setSortKey(key)
      setDescending(true)
    }
  }

  const SortHeader = ({
    label,
    sortField,
    align = 'right',
    title,
  }: {
    label: string
    sortField: SortKey
    align?: 'left' | 'right'
    title?: string
  }) => {
    const active = sortKey === sortField
    return (
      <th
        title={title}
        className={`px-3 py-2.5 text-xs font-medium whitespace-nowrap text-slate-600 ${
          align === 'right' ? 'text-right' : 'text-left'
        }`}
      >
        <button
          type="button"
          onClick={() => toggleSort(sortField)}
          className={`inline-flex cursor-pointer items-center gap-1 hover:text-slate-900 ${
            align === 'right' ? 'flex-row-reverse' : ''
          } ${active ? 'text-brand-700' : ''}`}
        >
          {label}
          {active ? (
            descending ? (
              <ArrowDown className="size-3" aria-hidden="true" />
            ) : (
              <ArrowUp className="size-3" aria-hidden="true" />
            )
          ) : (
            <ArrowUpDown className="size-3 opacity-30" aria-hidden="true" />
          )}
        </button>
      </th>
    )
  }

  return (
    <section className="card overflow-hidden">
      <header className="card-header">
        <div className="min-w-0">
          <h2 className="card-title">Karar Destek Tablosu</h2>
          <p className="mt-1 text-xs text-slate-500">
            {simpleView
              ? 'Basit görünüm: stok Min seviyesine düşünce Max seviyesine kadar tamamlanır.'
              : 'Teknik görünüm: talep tahmini, güvenlik stoku ve politika ayrıntıları.'}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={categoryFilter}
            onChange={(event) => setCategoryFilter(event.target.value)}
            aria-label="Kategoriye göre filtrele"
            className="cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
          >
            <option value="">Tüm kategoriler</option>
            {categories.map((category) => (
              <option key={category} value={category}>
                {labelFor(category)}
              </option>
            ))}
          </select>

          <div className="inline-flex rounded-lg border border-slate-300 p-0.5">
            <button
              type="button"
              onClick={() => setSimpleView(true)}
              className={`cursor-pointer rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                simpleView ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Basit
            </button>
            <button
              type="button"
              onClick={() => setSimpleView(false)}
              className={`cursor-pointer rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                !simpleView ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Teknik
            </button>
          </div>
        </div>
      </header>

      <div className="thin-scroll overflow-x-auto">
        <table className="w-full min-w-[980px] text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50">
              <SortHeader label="Kalem" sortField="display_name" align="left" />
              {showSiteColumn && (
                <th className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                  Yerleşke
                </th>
              )}
              <th className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                ABC / VED
              </th>

              {simpleView ? (
                <>
                  <SortHeader
                    label="Min"
                    sortField="min_level"
                    title="Bu seviyeye düşünce sipariş açılmalı (yeniden sipariş noktası)."
                  />
                  <SortHeader
                    label="Max"
                    sortField="max_level"
                    title="Sipariş sonrası ulaşılması hedeflenen seviye."
                  />
                  <SortHeader label="Mevcut" sortField="current_stock" />
                  <SortHeader
                    label="Sipariş Önerisi"
                    sortField="suggested_order_quantity"
                  />
                </>
              ) : (
                <>
                  <th
                    className="px-3 py-2.5 text-left text-xs font-medium text-slate-600"
                    title="Kalemin kategorisine göre seçilen hesaplama motoru."
                  >
                    Politika
                  </th>
                  <SortHeader
                    label="Yıllık Talep"
                    sortField="expected_demand_annual"
                    title="Seçilen motorla kestirilen yıllık beklenen talep."
                  />
                  <th className="px-3 py-2.5 text-right text-xs font-medium text-slate-600">
                    Güv. Stoku
                  </th>
                  <th className="px-3 py-2.5 text-right text-xs font-medium text-slate-600">
                    ROP
                  </th>
                  <th className="px-3 py-2.5 text-right text-xs font-medium text-slate-600">
                    Servis
                  </th>
                  <SortHeader
                    label="Kullanım Değeri"
                    sortField="annual_usage_value_try"
                    title="Yıllık talep × birim maliyet — ABC sınıfının dayanağı."
                  />
                </>
              )}

              <th className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                Durum
              </th>
            </tr>
          </thead>

          <tbody className="divide-y divide-slate-100">
            {sorted.map((decision) => (
              <tr
                key={`${decision.code}-${decision.site_code}`}
                className={`transition-colors hover:bg-slate-50 ${
                  STATUS_PRESENTATION[decision.stock_status].rowClass
                }`}
              >
                <td className="px-3 py-2.5">
                  <div className="flex items-start gap-1.5">
                    <div className="min-w-0">
                      <p className="font-medium whitespace-nowrap text-slate-900">
                        {decision.display_name}
                      </p>
                      <p className="text-xs whitespace-nowrap text-slate-500">
                        {decision.subcategory ?? labelFor(decision.category)}
                      </p>
                    </div>
                    {decision.policy_overridden_by_criticality && (
                      <span
                        title="Bu kalem Hayati sınıfta olduğu için politikası Min-Max'a yükseltildi."
                        className="mt-0.5"
                      >
                        <Info className="size-3.5 text-caution-500" aria-hidden="true" />
                      </span>
                    )}
                  </div>
                </td>

                {showSiteColumn && (
                  <td className="px-3 py-2.5 text-xs whitespace-nowrap text-slate-600">
                    {decision.site_code}
                  </td>
                )}

                <td className="px-3 py-2.5">
                  <div className="flex items-center gap-1">
                    {decision.abc_class && (
                      <span
                        title={`ABC sınıfı: ${decision.abc_class}`}
                        className={`grid size-5 place-items-center rounded text-[10px] font-bold ${
                          ABC_BADGE[decision.abc_class]
                        }`}
                      >
                        {decision.abc_class}
                      </span>
                    )}
                    <span
                      title={VED_DESCRIPTION[decision.criticality_class]}
                      className={`rounded px-1.5 py-0.5 text-[10px] font-medium whitespace-nowrap ${
                        VED_BADGE[decision.criticality_class]
                      }`}
                    >
                      {decision.criticality_label}
                    </span>
                  </div>
                </td>

                {simpleView ? (
                  <>
                    <td className="tabular px-3 py-2.5 text-right text-slate-700">
                      {formatDecimal(decision.min_level)}
                    </td>
                    <td className="tabular px-3 py-2.5 text-right text-slate-700">
                      {formatDecimal(decision.max_level)}
                    </td>
                    <td className="tabular px-3 py-2.5 text-right font-medium text-slate-900">
                      {decision.current_stock === null
                        ? '—'
                        : formatDecimal(decision.current_stock)}
                    </td>
                    <td className="tabular px-3 py-2.5 text-right">
                      {decision.suggested_order_quantity > 0 ? (
                        <span className="font-semibold text-brand-700">
                          {formatDecimal(decision.suggested_order_quantity)}
                        </span>
                      ) : (
                        <span className="text-slate-400">—</span>
                      )}
                    </td>
                  </>
                ) : (
                  <>
                    <td className="px-3 py-2.5">
                      <span
                        title={decision.policy_rationale}
                        className={`inline-block cursor-help rounded px-2 py-0.5 text-[10px] font-medium whitespace-nowrap ${
                          POLICY_BADGE[decision.policy] ?? 'bg-slate-100 text-slate-600'
                        }`}
                      >
                        {decision.policy_label}
                      </span>
                    </td>
                    <td className="tabular px-3 py-2.5 text-right text-slate-700">
                      {formatDecimal(decision.expected_demand_annual)}
                    </td>
                    <td className="tabular px-3 py-2.5 text-right text-slate-700">
                      {formatDecimal(decision.safety_stock)}
                    </td>
                    <td className="tabular px-3 py-2.5 text-right text-slate-700">
                      {formatDecimal(decision.reorder_point)}
                    </td>
                    <td className="tabular px-3 py-2.5 text-right text-slate-700">
                      {formatPercent(decision.service_level)}
                    </td>
                    <td className="tabular px-3 py-2.5 text-right text-slate-700">
                      {formatCurrency(decision.annual_usage_value_try)}
                    </td>
                  </>
                )}

                <td className="px-3 py-2.5">
                  <StatusBadge status={decision.stock_status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="border-t border-slate-200 px-5 py-3 text-xs text-slate-500">
        {sorted.length} kalem gösteriliyor. Kırmızı satırlar sipariş eşiğini aşan kalemleri
        gösterir. <span className="text-caution-600">ⓘ</span> işareti, kalemin Hayati
        sınıfta olduğu için politikasının yükseltildiğini belirtir.
      </p>
    </section>
  )
}
