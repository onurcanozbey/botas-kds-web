/**
 * Genel Özet
 * ===========
 *
 * Tüm yerleşkelerin birleşik görünümü: toplam stok değeri, ABC dağılımı,
 * açık sipariş sayısı ve yerleşke kırılımı.
 *
 * Bu sayfa yerleşke filtresinden ETKİLENMEZ — amacı zaten bütünü göstermek.
 * Tek bir yerleşkeye odaklanmak için Envanter sayfası kullanılır.
 */

import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertOctagon,
  Boxes,
  ClipboardList,
  Layers,
  ShieldAlert,
  Wallet,
} from 'lucide-react'
import { useCatalogStore } from '../store/useCatalogStore'
import {
  formatCompactCurrency,
  formatDecimal,
  formatInteger,
  formatPercent,
} from '../lib/format'
import { ABC_BADGE, ABC_DESCRIPTION } from '../lib/labels'
import { Card, ErrorBanner, Spinner } from '../components/ui'
import type { AbcClass } from '../types'

function StatCard({
  icon,
  label,
  value,
  detail,
  tone = 'neutral',
}: {
  icon: React.ReactNode
  label: string
  value: string
  detail?: string
  tone?: 'neutral' | 'critical' | 'healthy'
}) {
  const toneClass =
    tone === 'critical'
      ? 'bg-critical-50 text-critical-600'
      : tone === 'healthy'
        ? 'bg-healthy-50 text-healthy-600'
        : 'bg-brand-50 text-brand-600'

  return (
    <div className="card flex items-start gap-3 p-4">
      <div className={`grid size-9 shrink-0 place-items-center rounded-lg ${toneClass}`}>
        {icon}
      </div>
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <p className="tabular mt-0.5 text-2xl leading-tight font-semibold text-slate-900">
          {value}
        </p>
        {detail && <p className="mt-1 text-xs text-slate-500">{detail}</p>}
      </div>
    </div>
  )
}

export function OverviewPage() {
  const overview = useCatalogStore((state) => state.overview)
  const loading = useCatalogStore((state) => state.loadingAnalysis)
  const error = useCatalogStore((state) => state.error)
  const loadOverview = useCatalogStore((state) => state.loadOverview)

  useEffect(() => {
    void loadOverview()
  }, [loadOverview])

  if (loading && !overview) {
    return (
      <div className="flex items-center justify-center gap-3 py-24 text-slate-500">
        <Spinner className="size-5" />
        <span className="text-sm">Tüm yerleşkeler değerlendiriliyor…</span>
      </div>
    )
  }

  if (error && !overview) {
    return <ErrorBanner message={error} onRetry={() => void loadOverview()} />
  }

  if (!overview) return null

  const { kpi, abc_distribution: abc, sites } = overview

  // Kapsamı sınırlı kullanıcıya (yerleşke yöneticisi) sunucu tek yerleşke
  // döndürür; "tüm yerleşkeler" demek yanıltıcı olurdu.
  const scopeLabel =
    kpi.site_count === 1
      ? 'Bu yerleşkedeki eldeki stok'
      : 'Tüm yerleşkelerdeki eldeki stok'

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
          Genel Özet
        </h2>
        <p className="mt-0.5 text-xs text-slate-500">
          {kpi.site_count} yerleşke · {kpi.category_count} kategori ·{' '}
          {kpi.item_count} kalem-yerleşke kombinasyonu
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <StatCard
          icon={<Wallet className="size-5" />}
          label="Toplam Stok Değeri"
          value={formatCompactCurrency(kpi.total_stock_value_try)}
          detail={scopeLabel}
        />
        <StatCard
          icon={<AlertOctagon className="size-5" />}
          label="Sipariş Eşiği Aşan"
          value={formatInteger(kpi.reorder_triggered_count)}
          detail={`${kpi.warning_count} kalem sınırda`}
          tone={kpi.reorder_triggered_count > 0 ? 'critical' : 'healthy'}
        />
        <StatCard
          icon={<ShieldAlert className="size-5" />}
          label="Hayati Kalemde Açık"
          value={formatInteger(kpi.vital_at_risk_count)}
          detail="VED: Hayati sınıfı, stok eşiğin altında"
          tone={kpi.vital_at_risk_count > 0 ? 'critical' : 'healthy'}
        />
        <StatCard
          icon={<ClipboardList className="size-5" />}
          label="Açık Sipariş"
          value={formatInteger(overview.open_order_count)}
          detail={formatCompactCurrency(overview.total_open_order_value_try)}
        />
        <StatCard
          icon={<Boxes className="size-5" />}
          label="Yıllık Beklenen Talep"
          value={formatDecimal(kpi.total_expected_demand_annual)}
          detail="Tüm kategoriler toplamı"
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-2">
        {/* ---- ABC dağılımı ---- */}
        <Card
          title="ABC Dağılımı"
          subtitle="Kalem sayısı ile parasal değer arasındaki Pareto ilişkisi."
        >
          <div className="space-y-3">
            {(['A', 'B', 'C'] as AbcClass[]).map((abcClass) => {
              const bucket = abc[abcClass]
              if (!bucket) return null
              return (
                <div key={abcClass}>
                  <div className="mb-1 flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span
                        className={`grid size-6 place-items-center rounded text-xs font-bold ${ABC_BADGE[abcClass]}`}
                      >
                        {abcClass}
                      </span>
                      <span className="text-xs text-slate-600">
                        {ABC_DESCRIPTION[abcClass]}
                      </span>
                    </div>
                    <span className="tabular text-xs font-medium text-slate-700">
                      {formatInteger(bucket.item_count)} kalem ·{' '}
                      {formatPercent(bucket.value_share)}
                    </span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-brand-500"
                      style={{ width: `${Math.max(bucket.value_share * 100, 1)}%` }}
                    />
                  </div>
                </div>
              )
            })}
          </div>

          <p className="mt-4 rounded-lg bg-slate-50 px-3 py-2.5 text-xs leading-relaxed text-slate-600">
            <span className="font-medium text-slate-700">Yorum:</span> A sınıfı{' '}
            {formatPercent(abc.A?.item_share ?? 0)} kalem, toplam değerin{' '}
            {formatPercent(abc.A?.value_share ?? 0)}’ini oluşturuyor. Yönetim dikkati
            öncelikle bu kalemlere yoğunlaşmalı — ancak ucuz olup{' '}
            <strong>hayati</strong> sınıftaki kalemler (ör. koruyucu ekipman) ABC’de C
            görünse bile en yüksek önceliktedir.
          </p>
        </Card>

        {/* ---- Yerleşke kırılımı ---- */}
        <Card
          title="Yerleşke Kırılımı"
          subtitle="Her tesisin stok değeri ve açık sipariş durumu."
        >
          <div className="thin-scroll -mx-5 -my-5 overflow-x-auto">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50">
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Yerleşke
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Kalem
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Stok Değeri
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Sipariş Eşiği
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Açık Sipariş
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sites.map((site) => (
                  <tr key={site.site_code} className="hover:bg-slate-50">
                    <td className="px-4 py-2.5">
                      <p className="font-medium text-slate-900">{site.site_name}</p>
                      <p className="text-xs text-slate-500">{site.site_code}</p>
                    </td>
                    <td className="tabular px-4 py-2.5 text-right text-slate-700">
                      {formatInteger(site.item_count)}
                    </td>
                    <td className="tabular px-4 py-2.5 text-right text-slate-700">
                      {formatCompactCurrency(site.stock_value_try)}
                    </td>
                    <td className="tabular px-4 py-2.5 text-right">
                      <span
                        className={
                          site.reorder_triggered_count > 0
                            ? 'font-semibold text-critical-700'
                            : 'text-slate-500'
                        }
                      >
                        {formatInteger(site.reorder_triggered_count)}
                      </span>
                      {site.vital_at_risk_count > 0 && (
                        <span
                          className="ml-1 text-xs text-critical-600"
                          title="Hayati sınıftaki kalemler"
                        >
                          ({site.vital_at_risk_count} hayati)
                        </span>
                      )}
                    </td>
                    <td className="tabular px-4 py-2.5 text-right text-slate-700">
                      {formatInteger(site.open_order_count)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      {/* ---- Öncelikli sipariş listesi ---- */}
      {kpi.reorder_triggered_items.length > 0 && (
        <Card
          title="Öncelikli Sipariş Önerileri"
          subtitle="ABC × VED önceliğine göre sıralanmış, eşiği aşan kalemler."
          actions={
            <Link to="/siparisler" className="btn-secondary py-1.5 text-xs">
              <ClipboardList className="size-3.5" aria-hidden="true" />
              Sipariş Takibine Git
            </Link>
          }
        >
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {kpi.reorder_triggered_items.slice(0, 12).map((item) => (
              <div
                key={`${item.code}-${item.site_code}`}
                className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2"
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-900">
                    {item.display_name}
                  </p>
                  <p className="text-xs text-slate-500">
                    {item.site_code}
                    {item.criticality_class === 'VITAL' && (
                      <span className="ml-1.5 font-medium text-critical-600">· Hayati</span>
                    )}
                  </p>
                </div>
                <span className="tabular shrink-0 rounded-md bg-brand-50 px-2 py-1 text-xs font-semibold text-brand-700">
                  {formatDecimal(item.suggested_order_quantity)} adet
                </span>
              </div>
            ))}
          </div>
          {kpi.reorder_triggered_items.length > 12 && (
            <p className="mt-3 text-xs text-slate-500">
              …ve {kpi.reorder_triggered_items.length - 12} kalem daha.
            </p>
          )}
        </Card>
      )}

      {kpi.reorder_triggered_items.length === 0 && (
        <div className="flex items-center gap-3 rounded-xl border border-healthy-200 bg-healthy-50 p-4">
          <Layers className="size-5 shrink-0 text-healthy-600" aria-hidden="true" />
          <p className="text-sm text-healthy-800">
            Hiçbir yerleşkede sipariş eşiği aşılmadı. Tüm kalemlerde stok, hesaplanan
            yeniden sipariş noktasının üzerinde.
          </p>
        </div>
      )}
    </div>
  )
}
