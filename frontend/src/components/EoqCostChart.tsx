/**
 * EOQ Maliyet Dengesi Grafiği
 * =============================
 *
 * Klasik EOQ dengesini görselleştirir: sipariş miktarı (Q) büyüdükçe yıllık
 * sipariş maliyeti düşer ama elde tutma maliyeti artar. Toplam maliyet
 * eğrisinin minimumu, optimum sipariş miktarı Q*'a karşılık gelir ve dikey
 * referans çizgisiyle işaretlenir.
 *
 * Donanım türü seçicisi ile hangi kalemin dengesine bakılacağı seçilir.
 */

import { useEffect, useState } from 'react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { DecisionRow, EoqCurve } from '../types'
import { formatAxisNumber, formatCurrency, formatDecimal } from '../lib/format'
import { Card, EmptyState } from './ui'

interface Props {
  curves: EoqCurve[]
  results: DecisionRow[]
}

export function EoqCostChart({ curves, results }: Props) {
  const [selected, setSelected] = useState<string>('')

  // Yeni bir analiz geldiğinde (veya seçili tür artık listede yoksa) seçimi
  // geçerli bir değere sabitle.
  useEffect(() => {
    if (curves.length === 0) return
    if (!curves.some((curve) => curve.hardware_type === selected)) {
      setSelected(curves[0].hardware_type)
    }
  }, [curves, selected])

  const curve = curves.find((item) => item.hardware_type === selected)
  const row = results.find((item) => item.hardware_type === selected)

  if (curves.length === 0 || !curve) {
    return (
      <Card title="EOQ Maliyet Dengesi">
        <EmptyState title="Gösterilecek maliyet eğrisi yok." />
      </Card>
    )
  }

  return (
    <Card
      title="EOQ Maliyet Dengesi"
      subtitle="Toplam maliyet eğrisinin minimumu, optimum sipariş miktarı Q*'ı verir."
      actions={
        <select
          value={selected}
          onChange={(event) => setSelected(event.target.value)}
          aria-label="Donanım türü seçin"
          className="cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          {curves.map((item) => (
            <option key={item.hardware_type} value={item.hardware_type}>
              {item.display_name}
            </option>
          ))}
        </select>
      }
    >
      <div className="h-80 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={curve.points} margin={{ top: 8, right: 16, bottom: 24, left: 12 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis
              dataKey="order_quantity"
              type="number"
              domain={['dataMin', 'dataMax']}
              tick={{ fontSize: 11, fill: '#64748b' }}
              tickFormatter={(value: number) => formatAxisNumber(value)}
              label={{
                value: 'Sipariş Miktarı (Q, adet)',
                position: 'insideBottom',
                offset: -12,
                style: { fontSize: 11, fill: '#64748b' },
              }}
            />
            <YAxis
              tick={{ fontSize: 11, fill: '#64748b' }}
              tickFormatter={(value: number) => formatAxisNumber(value)}
              label={{
                value: 'Yıllık Maliyet (TL)',
                angle: -90,
                position: 'insideLeft',
                style: { fontSize: 11, fill: '#64748b', textAnchor: 'middle' },
              }}
              width={70}
            />
            <Tooltip
              formatter={(value: number, name: string) => [formatCurrency(value), name]}
              labelFormatter={(label: number) => `Q = ${formatDecimal(label)} adet`}
              contentStyle={{
                fontSize: 12,
                borderRadius: 8,
                border: '1px solid #e2e8f0',
                boxShadow: '0 4px 12px rgb(15 23 42 / 0.08)',
              }}
            />
            <Legend wrapperStyle={{ paddingTop: 8, fontSize: 12 }} />

            <ReferenceLine
              x={curve.economic_order_quantity}
              stroke="var(--color-critical-500)"
              strokeDasharray="4 4"
              label={{
                value: `Q* = ${formatDecimal(curve.economic_order_quantity)}`,
                position: 'top',
                style: { fontSize: 11, fill: 'var(--color-critical-600)', fontWeight: 600 },
              }}
            />

            <Line
              type="monotone"
              dataKey="ordering_cost"
              name="Sipariş Maliyeti"
              stroke="var(--color-series-2)"
              strokeWidth={1.75}
              strokeDasharray="5 4"
              dot={false}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="holding_cost"
              name="Elde Tutma Maliyeti"
              stroke="var(--color-series-3)"
              strokeWidth={1.75}
              strokeDasharray="5 4"
              dot={false}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="total_cost"
              name="Toplam Maliyet"
              stroke="var(--color-series-1)"
              strokeWidth={2.75}
              dot={false}
              activeDot={{ r: 4 }}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>

      {row && (
        <dl className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[
            { label: 'Optimum Sipariş (Q*)', value: `${formatDecimal(row.economic_order_quantity)} adet` },
            { label: 'Yıllık Talep (D)', value: `${formatDecimal(row.expected_failures_annual)} adet` },
            { label: 'Yıllık Sipariş Sayısı', value: formatDecimal(row.orders_per_year) },
            { label: 'Minimum Toplam Maliyet', value: formatCurrency(row.total_annual_cost_try) },
          ].map((item) => (
            <div key={item.label} className="rounded-lg bg-slate-50 px-3 py-2">
              <dt className="text-[11px] text-slate-500">{item.label}</dt>
              <dd className="tabular mt-0.5 text-sm font-semibold text-slate-800">
                {item.value}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </Card>
  )
}
