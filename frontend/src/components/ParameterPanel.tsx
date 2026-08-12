/**
 * Hesaplama Parametreleri Paneli
 * ================================
 *
 * Servis seviyesi ve talep ufku kaydırıcıları. Değer değiştiğinde store
 * hesabı gecikmeli (debounce) olarak kendiliğinden yeniden tetikler; kullanıcı
 * ayrıca bir "Hesapla" düğmesine basmak zorunda değildir ve sayfa yenilenmez.
 */

import { RefreshCw, SlidersHorizontal } from 'lucide-react'
import { useKdsStore } from '../store/useKdsStore'
import { formatPercent } from '../lib/format'
import { Card, SliderField, Spinner } from './ui'

export function ParameterPanel() {
  const parameters = useKdsStore((state) => state.parameters)
  const setParameters = useKdsStore((state) => state.setParameters)
  const runAnalysis = useKdsStore((state) => state.runAnalysis)
  const isRecalculating = useKdsStore((state) => state.isRecalculating)
  const status = useKdsStore((state) => state.status)
  const hasData = useKdsStore(
    (state) => Boolean(state.failureHistory?.length && state.fleetInventory?.length),
  )

  const isBusy = isRecalculating || status === 'loading'

  return (
    <Card
      title="2 · Hesaplama Parametreleri"
      subtitle="Değeri değiştirdiğinizde tüm panel otomatik olarak yeniden hesaplanır."
      actions={
        <div className="flex items-center gap-2">
          {isBusy && (
            <span className="flex items-center gap-1.5 text-xs text-slate-500">
              <Spinner className="size-3.5" />
              Yenileniyor
            </span>
          )}
          <button
            type="button"
            onClick={() => void runAnalysis()}
            disabled={!hasData || isBusy}
            className="btn-secondary py-1.5 text-xs"
            title="Hesabı elle yeniden çalıştır"
          >
            <RefreshCw className="size-3.5" aria-hidden="true" />
            Yeniden Hesapla
          </button>
        </div>
      }
    >
      {!hasData ? (
        <p className="flex items-center gap-2 text-sm text-slate-500">
          <SlidersHorizontal className="size-4" aria-hidden="true" />
          Parametreleri ayarlamak için önce veri yükleyin veya demo verisi üretin.
        </p>
      ) : (
        <div className="grid gap-6 md:grid-cols-2">
          <SliderField
            label="Hedef Servis Seviyesi"
            display={formatPercent(parameters.service_level)}
            value={parameters.service_level}
            min={0.8}
            max={0.99}
            step={0.01}
            onChange={(value) => setParameters({ service_level: value })}
            hint="Tedarik süresi boyunca stoksuz kalmama olasılığı. Yükseldikçe güvenlik stoku ve elde tutma maliyeti artar."
          />

          <SliderField
            label="Yıllık Talep Ufku"
            display={`${parameters.annual_horizon_months} ay`}
            value={parameters.annual_horizon_months}
            min={1}
            max={36}
            step={1}
            onChange={(value) => setParameters({ annual_horizon_months: value })}
            hint="EOQ'nun talep (D) girdisi için kullanılan zaman ufku. Varsayılan 12 aydır."
          />

          <SliderField
            label="Risk Eğrisi Yaş Aralığı"
            display={`0 – ${parameters.hazard_curve_max_age_months} ay`}
            value={parameters.hazard_curve_max_age_months}
            min={24}
            max={240}
            step={12}
            onChange={(value) => setParameters({ hazard_curve_max_age_months: value })}
            hint="Arıza hızı grafiğinin çizileceği maksimum cihaz yaşı. Yalnızca görselleştirmeyi etkiler."
          />

          <div className="rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">
            <p className="mb-1 font-medium text-slate-700">Güvenlik stoku nasıl hesaplanıyor?</p>
            <p>
              <span className="font-mono">SS = z · σ_L</span> — buradaki σ_L, aynı Weibull
              modelinden tedarik süresi ufku için türetilen binom-toplamı standart
              sapmasıdır. Yani belirsizlik keyfi bir varsayım değil, talep tahminini
              üreten modelin kendi çıktısıdır.
            </p>
          </div>
        </div>
      )}
    </Card>
  )
}
