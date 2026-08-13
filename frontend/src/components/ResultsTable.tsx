/**
 * Karar Destek Sonuç Tablosu
 * ============================
 *
 * Donanım türü başına optimum sipariş miktarı (Q*), güvenlik stoku (SS),
 * yeniden sipariş noktası (ROP) ve maliyet kalemlerini listeler.
 *
 * Sütun başlıklarına tıklanarak sıralama yapılabilir; varsayılan sıralama
 * "sipariş tetiklenenler en üstte" mantığıyla stok açığına göredir, çünkü
 * kullanıcının önce görmesi gereken satırlar bunlardır.
 */

import { useMemo, useState } from 'react'
import { ArrowDown, ArrowUp, ArrowUpDown, Download } from 'lucide-react'
import type { DecisionRow } from '../types'
import { useKdsStore } from '../store/useKdsStore'
import {
  STATUS_PRESENTATION,
  formatCurrency,
  formatDecimal,
  formatInteger,
} from '../lib/format'
import { Card, Spinner, StatusBadge } from './ui'

type SortKey = keyof Pick<
  DecisionRow,
  | 'display_name'
  | 'weibull_shape_k'
  | 'fleet_size'
  | 'expected_failures_annual'
  | 'economic_order_quantity'
  | 'safety_stock'
  | 'reorder_point'
  | 'current_stock'
  | 'total_annual_cost_try'
  | 'min_level'
  | 'max_level'
>

interface ColumnDef {
  key: SortKey
  label: string
  /** Başlığın üzerine gelindiğinde gösterilecek açıklama. */
  title?: string
  align: 'left' | 'right'
  render: (row: DecisionRow) => string
}

/**
 * Basit görünüm — teknik olmayan kullanıcılar için.
 *
 * Weibull şekil parametresi, EOQ ve güvenlik stoku yerine tek bir kural
 * gösterilir: "stok Min'e düşünce Max'a kadar doldur". Aynı hesabın iki
 * farklı okur kitlesine sunulması gerekiyor; depo sorumlusuna k = 2,50
 * göstermek bilgi değil gürültüdür.
 */
const SIMPLE_COLUMNS: ColumnDef[] = [
  {
    key: 'display_name',
    label: 'Donanım Türü',
    align: 'left',
    render: (row) => row.display_name,
  },
  {
    key: 'min_level',
    label: 'Min',
    title: 'Stok bu seviyeye düştüğünde sipariş açılmalı (yeniden sipariş noktası).',
    align: 'right',
    render: (row) => formatDecimal(row.min_level),
  },
  {
    key: 'max_level',
    label: 'Max',
    title: 'Sipariş sonrası ulaşılması hedeflenen seviye (ROP + Q*).',
    align: 'right',
    render: (row) => formatDecimal(row.max_level),
  },
  {
    key: 'current_stock',
    label: 'Mevcut Stok',
    align: 'right',
    render: (row) => (row.current_stock === null ? '—' : formatDecimal(row.current_stock)),
  },
  {
    key: 'economic_order_quantity',
    label: 'Sipariş Miktarı',
    title: 'Sipariş açıldığında verilecek miktar.',
    align: 'right',
    render: (row) => formatDecimal(row.economic_order_quantity),
  },
  {
    key: 'total_annual_cost_try',
    label: 'Yıllık Maliyet',
    align: 'right',
    render: (row) => formatCurrency(row.total_annual_cost_try),
  },
]

const COLUMNS: ColumnDef[] = [
  {
    key: 'display_name',
    label: 'Donanım Türü',
    align: 'left',
    render: (row) => row.display_name,
  },
  {
    key: 'weibull_shape_k',
    label: 'k',
    title: 'Weibull şekil parametresi. k > 1 ise arıza hızı yaşla artıyor demektir.',
    align: 'right',
    render: (row) => row.weibull_shape_k.toFixed(2),
  },
  {
    key: 'fleet_size',
    label: 'Filo',
    title: 'Sahadaki toplam cihaz adedi.',
    align: 'right',
    render: (row) => formatInteger(row.fleet_size),
  },
  {
    key: 'expected_failures_annual',
    label: 'Bekl. Arıza',
    title: 'Seçilen ufuk içinde beklenen arıza sayısı (EOQ talep girdisi D).',
    align: 'right',
    render: (row) => formatDecimal(row.expected_failures_annual),
  },
  {
    key: 'economic_order_quantity',
    label: 'Q* (EOQ)',
    title: 'Toplam maliyeti minimize eden optimum sipariş miktarı.',
    align: 'right',
    render: (row) => formatDecimal(row.economic_order_quantity),
  },
  {
    key: 'safety_stock',
    label: 'Güv. Stoku',
    title: 'SS = z · σ_L — hedef servis seviyesini sağlayan tampon stok.',
    align: 'right',
    render: (row) => formatDecimal(row.safety_stock),
  },
  {
    key: 'reorder_point',
    label: 'ROP',
    title: 'Yeniden sipariş noktası = tedarik süresi talebi + güvenlik stoku.',
    align: 'right',
    render: (row) => formatDecimal(row.reorder_point),
  },
  {
    key: 'current_stock',
    label: 'Mevcut Stok',
    align: 'right',
    render: (row) => (row.current_stock === null ? '—' : formatDecimal(row.current_stock)),
  },
  {
    key: 'total_annual_cost_try',
    label: 'Yıllık Maliyet',
    title: 'Yıllık sipariş verme + elde tutma maliyeti toplamı.',
    align: 'right',
    render: (row) => formatCurrency(row.total_annual_cost_try),
  },
]

/** Sipariş tetiklenenler en üstte olacak şekilde durum önceliği. */
const STATUS_PRIORITY: Record<DecisionRow['stock_status'], number> = {
  REORDER: 0,
  WARNING: 1,
  OK: 2,
  UNKNOWN: 3,
}

export function ResultsTable({ rows }: { rows: DecisionRow[] }) {
  const [sortKey, setSortKey] = useState<SortKey | null>(null)
  const [descending, setDescending] = useState(true)
  const [simpleView, setSimpleView] = useState(false)

  const columns = simpleView ? SIMPLE_COLUMNS : COLUMNS

  const exportCsv = useKdsStore((state) => state.exportCsv)
  const exporting = useKdsStore((state) => state.exporting)

  const sorted = useMemo(() => {
    const copy = [...rows]

    if (sortKey === null) {
      // Varsayılan: aciliyet sırası (durum), sonra stok açığı büyükten küçüğe.
      return copy.sort((a, b) => {
        const byStatus = STATUS_PRIORITY[a.stock_status] - STATUS_PRIORITY[b.stock_status]
        if (byStatus !== 0) return byStatus
        return (b.stock_gap ?? -Infinity) - (a.stock_gap ?? -Infinity)
      })
    }

    return copy.sort((a, b) => {
      const left = a[sortKey]
      const right = b[sortKey]

      // null (bilinmeyen stok) her zaman sona düşsün.
      if (left === null) return 1
      if (right === null) return -1

      const comparison =
        typeof left === 'string' && typeof right === 'string'
          ? left.localeCompare(right, 'tr')
          : Number(left) - Number(right)

      return descending ? -comparison : comparison
    })
  }, [rows, sortKey, descending])

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setDescending((current) => !current)
    } else {
      setSortKey(key)
      setDescending(true)
    }
  }

  return (
    <Card
      title="Karar Destek Tablosu"
      subtitle={
        simpleView
          ? 'Basit görünüm: stok Min seviyesine düşünce Max seviyesine kadar tamamlanır.'
          : 'Donanım türü başına optimum sipariş politikası. Başlıklara tıklayarak sıralayabilirsiniz.'
      }
      actions={
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-300 p-0.5">
            <button
              type="button"
              onClick={() => setSimpleView(true)}
              className={`cursor-pointer rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                simpleView ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Basit
            </button>
            <button
              type="button"
              onClick={() => setSimpleView(false)}
              className={`cursor-pointer rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                !simpleView ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              Teknik
            </button>
          </div>

          <button
            type="button"
            onClick={() => void exportCsv('results')}
            disabled={exporting}
            className="btn-secondary py-1.5 text-xs"
          >
            {exporting ? <Spinner className="size-3.5" /> : <Download className="size-3.5" aria-hidden="true" />}
            CSV İndir
          </button>
        </div>
      }
      className="overflow-hidden"
    >
      <div className="thin-scroll -mx-5 -my-5 overflow-x-auto">
        <table className={`w-full text-sm ${simpleView ? 'min-w-[720px]' : 'min-w-[900px]'}`}>
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50">
              {columns.map((column) => {
                const isActive = sortKey === column.key
                return (
                  <th
                    key={column.key}
                    scope="col"
                    title={column.title}
                    className={`px-3 py-2.5 font-medium whitespace-nowrap text-slate-600 ${
                      column.align === 'right' ? 'text-right' : 'text-left'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => toggleSort(column.key)}
                      className={`inline-flex cursor-pointer items-center gap-1 text-xs hover:text-slate-900 ${
                        column.align === 'right' ? 'flex-row-reverse' : ''
                      } ${isActive ? 'text-brand-700' : ''}`}
                    >
                      {column.label}
                      {isActive ? (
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
              })}
              <th scope="col" className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                Durum
              </th>
            </tr>
          </thead>

          <tbody className="divide-y divide-slate-100">
            {sorted.map((row) => (
              <tr
                key={row.hardware_type}
                className={`transition-colors hover:bg-slate-50 ${
                  STATUS_PRESENTATION[row.stock_status].rowClass
                }`}
              >
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className={`px-3 py-2.5 whitespace-nowrap ${
                      column.align === 'right' ? 'tabular text-right' : 'text-left'
                    } ${column.key === 'display_name' ? 'font-medium text-slate-900' : 'text-slate-700'}`}
                  >
                    {column.render(row)}
                  </td>
                ))}
                <td className="px-3 py-2.5">
                  <StatusBadge status={row.stock_status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="mt-5 border-t border-slate-200 px-0 pt-4 text-xs text-slate-500">
        Kırmızı satırlar, mevcut stokun yeniden sipariş noktasının altına düştüğü ve
        sipariş açılması gereken donanım türlerini gösterir.
      </p>
    </Card>
  )
}
