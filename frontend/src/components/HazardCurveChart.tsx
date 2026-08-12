/**
 * Weibull Risk (Arıza Hızı) Eğrileri
 * ====================================
 *
 * Her donanım türü için h(t) = (k/λ)·(t/λ)^(k-1) eğrisini çizer. Eğimin pozitif
 * olduğu türler (k > 1) aşınma tipi davranış sergiler: cihaz yaşlandıkça yedek
 * parça ihtiyacı hızlanır.
 *
 * İkinci bir görünüm olarak güvenilirlik (sağkalım) eğrisi S(t) de sunulur;
 * "bu cihazların yüzde kaçı t ayı görür?" sorusunu doğrudan yanıtlar.
 *
 * Backend yalnızca sayısal seriyi gönderir (matplotlib PNG değil); çizim
 * tarayıcıda recharts ile yapıldığı için grafik etkileşimlidir.
 */

import { useMemo, useState } from 'react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { HazardCurve } from '../types'
import { describeShape, formatAxisNumber, formatPercent, seriesColor } from '../lib/format'
import { Card, EmptyState } from './ui'

type Metric = 'hazard_rate' | 'reliability'

const METRIC_CONFIG: Record<Metric, { label: string; axisLabel: string; description: string }> = {
  hazard_rate: {
    label: 'Arıza Hızı',
    axisLabel: 'Anlık arıza hızı h(t)',
    description:
      'Yukarı eğimli eğriler (k > 1) aşınma tipi davranışı gösterir: cihaz yaşlandıkça arıza riski artar.',
  },
  reliability: {
    label: 'Güvenilirlik',
    axisLabel: 'Sağkalım olasılığı S(t)',
    description:
      'Bir cihazın belirli bir yaşa arızalanmadan ulaşma olasılığı. Eğri ne kadar hızlı düşerse ömür o kadar kısadır.',
  },
}

/**
 * Ayrı eğrileri tek bir recharts veri dizisinde birleştirir.
 * Tüm eğriler backend'de aynı yaş ızgarası (linspace) üzerinde üretildiğinden
 * indeks bazlı birleştirme güvenlidir.
 */
function mergeCurves(curves: HazardCurve[], metric: Metric) {
  if (curves.length === 0) return []

  return curves[0].points.map((point, index) => {
    const row: Record<string, number> = { age_months: point.age_months }
    for (const curve of curves) {
      const value = curve.points[index]?.[metric]
      if (value !== undefined) row[curve.hardware_type] = value
    }
    return row
  })
}

export function HazardCurveChart({ curves }: { curves: HazardCurve[] }) {
  const [metric, setMetric] = useState<Metric>('hazard_rate')
  const data = useMemo(() => mergeCurves(curves, metric), [curves, metric])
  const config = METRIC_CONFIG[metric]

  const nameByType = useMemo(
    () => new Map(curves.map((curve) => [curve.hardware_type, curve.display_name])),
    [curves],
  )

  if (curves.length === 0) {
    return (
      <Card title="Risk (Arıza Hızı) Eğrileri">
        <EmptyState title="Gösterilecek eğri yok." />
      </Card>
    )
  }

  return (
    <Card
      title="Risk (Arıza Hızı) Eğrileri"
      subtitle={config.description}
      actions={
        <div className="inline-flex rounded-lg border border-slate-300 p-0.5">
          {(Object.keys(METRIC_CONFIG) as Metric[]).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => setMetric(key)}
              className={`cursor-pointer rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                metric === key
                  ? 'bg-brand-600 text-white'
                  : 'text-slate-600 hover:bg-slate-100'
              }`}
            >
              {METRIC_CONFIG[key].label}
            </button>
          ))}
        </div>
      }
    >
      <div className="h-80 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 16, bottom: 24, left: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis
              dataKey="age_months"
              type="number"
              domain={['dataMin', 'dataMax']}
              tick={{ fontSize: 11, fill: '#64748b' }}
              tickFormatter={(value: number) => String(Math.round(value))}
              label={{
                value: 'Cihaz Yaşı (ay)',
                position: 'insideBottom',
                offset: -12,
                style: { fontSize: 11, fill: '#64748b' },
              }}
            />
            <YAxis
              tick={{ fontSize: 11, fill: '#64748b' }}
              tickFormatter={(value: number) =>
                metric === 'reliability' ? formatPercent(value) : formatAxisNumber(value)
              }
              label={{
                value: config.axisLabel,
                angle: -90,
                position: 'insideLeft',
                style: { fontSize: 11, fill: '#64748b', textAnchor: 'middle' },
              }}
              width={70}
            />
            <Tooltip
              formatter={(value: number, name: string) => [
                metric === 'reliability' ? formatPercent(value) : value.toFixed(5),
                nameByType.get(name) ?? name,
              ]}
              labelFormatter={(label: number) => `Cihaz yaşı: ${Math.round(label)} ay`}
              contentStyle={{
                fontSize: 12,
                borderRadius: 8,
                border: '1px solid #e2e8f0',
                boxShadow: '0 4px 12px rgb(15 23 42 / 0.08)',
              }}
            />
            <Legend
              formatter={(value: string) => (
                <span className="text-xs text-slate-600">{nameByType.get(value) ?? value}</span>
              )}
              wrapperStyle={{ paddingTop: 8 }}
            />
            {curves.map((curve, index) => (
              <Line
                key={curve.hardware_type}
                type="monotone"
                dataKey={curve.hardware_type}
                stroke={seriesColor(index)}
                strokeWidth={2}
                dot={false}
                activeDot={{ r: 4 }}
                isAnimationActive={false}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>

      {/* Şekil parametresinin mühendislik yorumu */}
      <div className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {curves.map((curve, index) => {
          const shape = describeShape(curve.weibull_shape_k)
          return (
            <div
              key={curve.hardware_type}
              className="flex items-start gap-2 rounded-lg bg-slate-50 px-3 py-2"
            >
              <span
                className="mt-1.5 size-2 shrink-0 rounded-full"
                style={{ backgroundColor: seriesColor(index) }}
                aria-hidden="true"
              />
              <div className="min-w-0">
                <p className="truncate text-xs font-medium text-slate-800">
                  {curve.display_name}
                </p>
                <p className="tabular text-[11px] text-slate-500">
                  k = {curve.weibull_shape_k.toFixed(2)} · λ ={' '}
                  {curve.weibull_scale_lambda_months.toFixed(1)} ay
                </p>
                <p className="text-[11px] text-slate-600" title={shape.hint}>
                  {shape.label}
                </p>
              </div>
            </div>
          )
        })}
      </div>
    </Card>
  )
}
