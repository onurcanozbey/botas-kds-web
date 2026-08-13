/**
 * Envanter Sayfası
 * =================
 *
 * Seçili yerleşkenin (veya tümünün) karar destek tablosu ve KPI şeridi.
 * Yerleşke seçimi değiştiğinde veri otomatik yeniden çekilir; store'daki
 * yarış durumu koruması sayesinde yavaş dönen eski yanıtlar yok sayılır.
 */

import { useEffect } from 'react'
import {
  AlertOctagon,
  Boxes,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  Wallet,
} from 'lucide-react'
import { useCatalogStore } from '../store/useCatalogStore'
import {
  formatCompactCurrency,
  formatDecimal,
  formatInteger,
} from '../lib/format'
import { CatalogTable } from '../components/CatalogTable'
import { Card, ErrorBanner, InfoBanner, Spinner } from '../components/ui'

function Kpi({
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
        {detail && <p className="mt-1 truncate text-xs text-slate-500">{detail}</p>}
      </div>
    </div>
  )
}

export function InventoryPage() {
  const analysis = useCatalogStore((state) => state.analysis)
  const loading = useCatalogStore((state) => state.loadingAnalysis)
  const refreshing = useCatalogStore((state) => state.refreshing)
  const error = useCatalogStore((state) => state.error)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)
  const sites = useCatalogStore((state) => state.sites)
  const loadAnalysis = useCatalogStore((state) => state.loadAnalysis)

  // Yerleşke değişince yeniden yükle.
  useEffect(() => {
    void loadAnalysis()
  }, [loadAnalysis, selectedSiteId])

  const siteName =
    selectedSiteId === null
      ? 'Tüm Yerleşkeler'
      : (sites.find((s) => s.id === selectedSiteId)?.name ?? 'Yerleşke')

  if (loading && !analysis) {
    return (
      <div className="flex items-center justify-center gap-3 py-24 text-slate-500">
        <Spinner className="size-5" />
        <span className="text-sm">Kalemler kategori politikalarına göre hesaplanıyor…</span>
      </div>
    )
  }

  if (error && !analysis) {
    return <ErrorBanner message={error} onRetry={() => void loadAnalysis()} />
  }

  if (!analysis) return null

  const { kpi } = analysis

  return (
    <div
      className={`space-y-6 transition-opacity duration-200 ${
        refreshing ? 'opacity-60' : 'opacity-100'
      }`}
      aria-busy={refreshing}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
            Envanter · {siteName}
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            {kpi.item_count} kalem · {kpi.category_count} kategori
            {refreshing && ' · yenileniyor…'}
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadAnalysis()}
          disabled={refreshing}
          className="btn-secondary py-1.5 text-xs"
        >
          {refreshing ? <Spinner className="size-3.5" /> : <RefreshCw className="size-3.5" />}
          Yenile
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Kpi
          icon={<TrendingUp className="size-5" />}
          label="Yıllık Beklenen Talep"
          value={formatDecimal(kpi.total_expected_demand_annual)}
          detail="Tüm kategoriler toplamı"
        />
        <Kpi
          icon={<AlertOctagon className="size-5" />}
          label="Sipariş Eşiği Aşan"
          value={`${formatInteger(kpi.reorder_triggered_count)} / ${formatInteger(kpi.item_count)}`}
          detail={`${kpi.warning_count} kalem sınırda`}
          tone={kpi.reorder_triggered_count > 0 ? 'critical' : 'healthy'}
        />
        <Kpi
          icon={<ShieldAlert className="size-5" />}
          label="Hayati Kalemde Açık"
          value={formatInteger(kpi.vital_at_risk_count)}
          detail="VED: Hayati, stok eşiğin altında"
          tone={kpi.vital_at_risk_count > 0 ? 'critical' : 'healthy'}
        />
        <Kpi
          icon={<Wallet className="size-5" />}
          label="Stok Değeri"
          value={formatCompactCurrency(kpi.total_stock_value_try)}
          detail={`Yıllık maliyet ${formatCompactCurrency(kpi.total_annual_cost_try)}`}
        />
        <Kpi
          icon={<Boxes className="size-5" />}
          label="İzlenen Kalem"
          value={formatInteger(kpi.item_count)}
          detail={`${kpi.site_count} yerleşke`}
        />
      </div>

      {analysis.warnings.length > 0 && (
        <Card title="Veri Uyarıları">
          <ul className="space-y-1 text-xs text-slate-600">
            {analysis.warnings.slice(0, 8).map((warning, index) => (
              <li key={index}>• {warning}</li>
            ))}
          </ul>
        </Card>
      )}

      {selectedSiteId === null && (
        <InfoBanner>
          Tüm yerleşkeler gösteriliyor. Tek bir tesise odaklanmak için üst şeritteki
          yerleşke seçicisini kullanın.
        </InfoBanner>
      )}

      <CatalogTable decisions={analysis.decisions} showSiteColumn={selectedSiteId === null} />
    </div>
  )
}
