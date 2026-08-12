/**
 * Sipariş Uyarıları Paneli
 * ==========================
 *
 * KDS'nin "arızalar gerçekleşmeden önce harekete geç" vaadinin somut çıktısı:
 * stoku yeniden sipariş noktasının altına düşmüş donanım türlerini, kaç adet
 * açık olduğu ve önerilen sipariş miktarıyla birlikte öne çıkarır.
 *
 * Ayrıca pipeline'ın ürettiği (hesabı durdurmayan) veri uyarılarını gösterir —
 * örneğin filoda olup arıza geçmişi bulunmayan bir donanım türü.
 */

import { AlertTriangle, CheckCircle2, Info, PackagePlus } from 'lucide-react'
import type { AnalysisWarning, DecisionRow } from '../types'
import { formatDecimal } from '../lib/format'

interface Props {
  rows: DecisionRow[]
  warnings: AnalysisWarning[]
}

export function AlertsPanel({ rows, warnings }: Props) {
  const triggered = rows.filter((row) => row.stock_status === 'REORDER')
  const borderline = rows.filter((row) => row.stock_status === 'WARNING')

  return (
    <div className="space-y-3">
      {/* ---- Kritik: sipariş tetiklenmeli ------------------------------- */}
      {triggered.length > 0 ? (
        <div className="rounded-xl border border-critical-200 bg-critical-50 p-4">
          <div className="flex items-start gap-3">
            <AlertTriangle
              className="mt-0.5 size-5 shrink-0 text-critical-600"
              aria-hidden="true"
            />
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-critical-800">
                {triggered.length} donanım türünde sipariş eşiği aşıldı
              </h3>
              <p className="mt-0.5 text-xs text-critical-700">
                Mevcut stok, yeniden sipariş noktasının altında. Tedarik süresi
                dolmadan sipariş açılması önerilir.
              </p>

              <ul className="mt-3 space-y-2">
                {triggered.map((row) => (
                  <li
                    key={row.hardware_type}
                    className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-white px-3 py-2 ring-1 ring-critical-200"
                  >
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-900">{row.display_name}</p>
                      <p className="tabular text-xs text-slate-600">
                        Mevcut {formatDecimal(row.current_stock ?? 0)} adet · ROP{' '}
                        {formatDecimal(row.reorder_point)} adet · tedarik süresi{' '}
                        {formatDecimal(row.lead_time_days)} gün
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2 rounded-md bg-critical-50 px-2.5 py-1.5">
                      <PackagePlus className="size-4 text-critical-600" aria-hidden="true" />
                      <span className="tabular text-xs font-semibold text-critical-700">
                        Önerilen sipariş: {formatDecimal(row.economic_order_quantity)} adet
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      ) : (
        <div className="flex items-start gap-3 rounded-xl border border-healthy-200 bg-healthy-50 p-4">
          <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-healthy-600" aria-hidden="true" />
          <div>
            <h3 className="text-sm font-semibold text-healthy-800">
              Sipariş eşiği aşılan donanım türü yok
            </h3>
            <p className="mt-0.5 text-xs text-healthy-700">
              Tüm türlerde mevcut stok, hesaplanan yeniden sipariş noktasının üzerinde.
            </p>
          </div>
        </div>
      )}

      {/* ---- Sınırda olanlar -------------------------------------------- */}
      {borderline.length > 0 && (
        <div className="flex items-start gap-3 rounded-xl border border-caution-200 bg-caution-50 p-4">
          <AlertTriangle className="mt-0.5 size-5 shrink-0 text-caution-600" aria-hidden="true" />
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-caution-800">
              {borderline.length} tür sipariş eşiğinin hemen üzerinde
            </h3>
            <p className="mt-0.5 text-xs text-caution-700">
              {borderline.map((row) => row.display_name).join(', ')} — stok, ROP'un %25
              bandı içinde. Yakın takip önerilir.
            </p>
          </div>
        </div>
      )}

      {/* ---- Veri uyarıları --------------------------------------------- */}
      {warnings.length > 0 && (
        <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4">
          <Info className="mt-0.5 size-5 shrink-0 text-slate-500" aria-hidden="true" />
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-slate-700">Veri uyarıları</h3>
            <ul className="mt-1 space-y-1 text-xs text-slate-600">
              {warnings.map((warning, index) => (
                <li key={index}>• {warning.message}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  )
}
