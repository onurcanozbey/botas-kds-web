/**
 * Ana Kapsayıcı (Dashboard)
 * ===========================
 *
 * Tüm bileşen ağacını üç adımlı akışta düzenler:
 *
 *   1) Veri Girdisi        -> DataUploader
 *   2) Parametreler        -> ParameterPanel
 *   3) Çıktı ve Raporlama  -> KpiCards / AlertsPanel / grafikler / ResultsTable
 *
 * Sonuç bölümü yalnızca analiz hazır olduğunda görünür. Parametre değişip
 * hesap yenilenirken bölüm ekranda kalır (yalnızca hafifçe soluklaşır);
 * böylece kullanıcı boş ekranla karşılaşmaz ve sayfa hiç yeniden yüklenmez.
 */

import { BarChart3, FileDown, Loader2 } from 'lucide-react'
import { useKdsStore } from '../store/useKdsStore'
import { DataUploader } from './DataUploader'
import { ParameterPanel } from './ParameterPanel'
import { KpiCards } from './KpiCards'
import { AlertsPanel } from './AlertsPanel'
import { HazardCurveChart } from './HazardCurveChart'
import { EoqCostChart } from './EoqCostChart'
import { CohortChart } from './CohortChart'
import { ResultsTable } from './ResultsTable'
import { Card, EmptyState, ErrorBanner, Spinner } from './ui'
import { formatPercent } from '../lib/format'

function LoadingState() {
  return (
    <Card title="3 · Çıktı ve Raporlama">
      <div className="flex flex-col items-center gap-3 py-12">
        <Loader2 className="size-7 animate-spin text-brand-600" aria-hidden="true" />
        <p className="text-sm text-slate-600">
          Weibull parametreleri kestiriliyor ve stok politikası hesaplanıyor…
        </p>
      </div>
    </Card>
  )
}

export function Dashboard() {
  const analysis = useKdsStore((state) => state.analysis)
  const status = useKdsStore((state) => state.status)
  const error = useKdsStore((state) => state.error)
  const isRecalculating = useKdsStore((state) => state.isRecalculating)
  const runAnalysis = useKdsStore((state) => state.runAnalysis)
  const exportCsv = useKdsStore((state) => state.exportCsv)
  const exporting = useKdsStore((state) => state.exporting)
  const hasData = useKdsStore(
    (state) => Boolean(state.failureHistory?.length && state.fleetInventory?.length),
  )

  // Sayfa kabuğu (App.tsx) zaten <main> ve kenar boşluğu sağlıyor; burada
  // ikinci bir <main> açmak geçersiz HTML üretirdi.
  return (
    <div className="space-y-6">
      <DataUploader />
      <ParameterPanel />

      {/* ---- 3. Adım: Çıktı ------------------------------------------------ */}
      {status === 'loading' && !analysis ? (
        <LoadingState />
      ) : analysis ? (
        <section
          className={`space-y-6 transition-opacity duration-200 ${
            isRecalculating ? 'opacity-60' : 'opacity-100'
          }`}
          aria-busy={isRecalculating}
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
                3 · Çıktı ve Raporlama
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Servis seviyesi {formatPercent(analysis.parameters.service_level)} ·{' '}
                {analysis.parameters.annual_horizon_months} aylık talep ufku ·{' '}
                {analysis.results.length} donanım türü
              </p>
            </div>

            <button
              type="button"
              onClick={() => void exportCsv('cohort_detail')}
              disabled={exporting}
              className="btn-secondary py-1.5 text-xs"
              title="Yaş kohortu bazındaki ayrıntılı arıza olasılıklarını indir"
            >
              {exporting ? (
                <Spinner className="size-3.5" />
              ) : (
                <FileDown className="size-3.5" aria-hidden="true" />
              )}
              Kohort Detayı (CSV)
            </button>
          </div>

          {error && <ErrorBanner message={error} onRetry={() => void runAnalysis()} />}

          <KpiCards kpi={analysis.kpi} />

          <AlertsPanel rows={analysis.results} warnings={analysis.warnings} />

          <ResultsTable rows={analysis.results} />

          <div className="grid gap-6 2xl:grid-cols-2">
            <HazardCurveChart curves={analysis.hazard_curves} />
            <EoqCostChart curves={analysis.eoq_curves} results={analysis.results} />
          </div>

          <CohortChart cohorts={analysis.cohort_detail} results={analysis.results} />
        </section>
      ) : (
        <Card title="3 · Çıktı ve Raporlama">
          {error ? (
            <ErrorBanner
              message={error}
              onRetry={hasData ? () => void runAnalysis() : undefined}
            />
          ) : (
            <EmptyState
              icon={<BarChart3 className="size-10" aria-hidden="true" />}
              title="Henüz hesaplanmış bir sonuç yok."
              description="Yukarıdan sentetik demo verisi üretin veya kendi arıza geçmişi ve filo envanteri dosyalarınızı yükleyin; sonuçlar otomatik olarak burada belirecek."
            />
          )}
        </Card>
      )}
    </div>
  )
}
