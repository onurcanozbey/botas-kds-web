/**
 * Durum Özet Kartları (KPI Cards)
 * =================================
 *
 * Panelin en üstündeki özet metrik şeridi. Değerler backend'in `kpi` bloğundan
 * gelir — frontend'de yeniden toplama yapılmaz; böylece kartlardaki sayı ile
 * tablodaki satırların toplamı hiçbir zaman birbirinden ayrışmaz.
 */

import type { ReactNode } from 'react'
import {
  AlertOctagon,
  Boxes,
  ShieldCheck,
  TrendingUp,
  Wallet,
} from 'lucide-react'
import type { KpiSummary } from '../types'
import { formatCompactCurrency, formatDecimal, formatInteger } from '../lib/format'

type Tone = 'neutral' | 'critical' | 'caution' | 'healthy'

const TONE_STYLES: Record<Tone, { icon: string; value: string }> = {
  neutral: { icon: 'bg-brand-50 text-brand-600', value: 'text-slate-900' },
  critical: { icon: 'bg-critical-50 text-critical-600', value: 'text-critical-700' },
  caution: { icon: 'bg-caution-50 text-caution-600', value: 'text-caution-700' },
  healthy: { icon: 'bg-healthy-50 text-healthy-600', value: 'text-healthy-700' },
}

interface KpiCardProps {
  icon: ReactNode
  label: string
  value: string
  unit?: string
  detail?: string
  tone?: Tone
}

function KpiCard({ icon, label, value, unit, detail, tone = 'neutral' }: KpiCardProps) {
  const styles = TONE_STYLES[tone]
  return (
    <div className="card flex items-start gap-3 p-4">
      <div className={`grid size-9 shrink-0 place-items-center rounded-lg ${styles.icon}`}>
        {icon}
      </div>
      <div className="min-w-0">
        <p className="text-xs font-medium text-slate-500">{label}</p>
        <p className={`tabular mt-0.5 text-2xl leading-tight font-semibold ${styles.value}`}>
          {value}
          {unit && <span className="ml-1 text-sm font-normal text-slate-500">{unit}</span>}
        </p>
        {detail && <p className="mt-1 truncate text-xs text-slate-500" title={detail}>{detail}</p>}
      </div>
    </div>
  )
}

export function KpiCards({ kpi }: { kpi: KpiSummary }) {
  const hasAlert = kpi.reorder_triggered_count > 0

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
      <KpiCard
        icon={<TrendingUp className="size-5" aria-hidden="true" />}
        label="Toplam Beklenen Arıza"
        value={formatDecimal(kpi.total_expected_failures_annual)}
        unit="adet/yıl"
        detail={
          kpi.highest_risk_type
            ? `En riskli: ${kpi.highest_risk_type.display_name} (${formatDecimal(
                kpi.highest_risk_type.expected_failures_annual,
              )})`
            : undefined
        }
      />

      <KpiCard
        icon={<AlertOctagon className="size-5" aria-hidden="true" />}
        label="Kritik Stok Uyarıları"
        value={formatInteger(kpi.reorder_triggered_count)}
        unit={`/ ${kpi.hardware_type_count} tür`}
        tone={hasAlert ? 'critical' : 'healthy'}
        detail={
          hasAlert
            ? kpi.reorder_triggered_types.join(', ')
            : 'Hiçbir türde sipariş eşiği aşılmadı'
        }
      />

      <KpiCard
        icon={<ShieldCheck className="size-5" aria-hidden="true" />}
        label="Toplam Güvenlik Stoku"
        value={formatDecimal(kpi.total_safety_stock)}
        unit="adet"
        detail={kpi.warning_count > 0 ? `${kpi.warning_count} tür sınırda` : undefined}
        tone={kpi.warning_count > 0 ? 'caution' : 'neutral'}
      />

      <KpiCard
        icon={<Wallet className="size-5" aria-hidden="true" />}
        label="Toplam Yıllık Maliyet"
        value={formatCompactCurrency(kpi.total_annual_cost_try)}
        detail="Sipariş + elde tutma maliyeti"
      />

      <KpiCard
        icon={<Boxes className="size-5" aria-hidden="true" />}
        label="İzlenen Filo"
        value={formatInteger(kpi.total_fleet_size)}
        unit="cihaz"
        detail={`${kpi.hardware_type_count} donanım türü`}
      />
    </div>
  )
}
