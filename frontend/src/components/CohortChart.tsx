/**
 * Filo Yaş Kohortu Analizi
 * ==========================
 *
 * "Beklenen arıza sayısı nereden geliyor?" sorusunu yanıtlar.
 *
 * Sol eksende her yaş kohortundaki cihaz adedi (çubuk), sağ eksende o kohorttan
 * beklenen arıza sayısı (çizgi) gösterilir. Gerçek kurumsal filolar tek bir
 * "ortalama yaş" ile temsil edilemez; farklı satın alma dönemlerinden gelen
 * cihaz grupları çok modlu bir yaş dağılımı oluşturur. Bu grafik, modelin neden
 * kohort bazlı hesap yaptığını görünür kılar: yaşlı kohortlar, sayıca az olsalar
 * bile toplam talebin büyük kısmını üretebilir.
 */

import { useEffect, useMemo, useState } from 'react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { CohortRow, DecisionRow } from '../types'
import { formatDecimal, formatInteger, formatPercent } from '../lib/format'
import { Card, EmptyState } from './ui'

interface Props {
  cohorts: CohortRow[]
  results: DecisionRow[]
}

/** Tek yaş adımları grafiği okunamaz hale getirdiği için kohortlar gruplanır. */
const AGE_BUCKET_MONTHS = 3

interface Bucket {
  age_label: string
  age_start: number
  quantity: number
  expected_failures: number
}

function bucketCohorts(rows: CohortRow[]): Bucket[] {
  const buckets = new Map<number, Bucket>()

  for (const row of rows) {
    const start = Math.floor(row.device_age_months / AGE_BUCKET_MONTHS) * AGE_BUCKET_MONTHS
    const existing = buckets.get(start)

    if (existing) {
      existing.quantity += row.quantity
      existing.expected_failures += row.expected_failures
    } else {
      buckets.set(start, {
        age_start: start,
        age_label: `${start}-${start + AGE_BUCKET_MONTHS - 1}`,
        quantity: row.quantity,
        expected_failures: row.expected_failures,
      })
    }
  }

  return [...buckets.values()]
    .sort((a, b) => a.age_start - b.age_start)
    .map((bucket) => ({
      ...bucket,
      expected_failures: Number(bucket.expected_failures.toFixed(2)),
    }))
}

export function CohortChart({ cohorts, results }: Props) {
  const [selected, setSelected] = useState<string>('')

  const availableTypes = useMemo(
    () =>
      results.map((row) => ({
        hardware_type: row.hardware_type,
        display_name: row.display_name,
      })),
    [results],
  )

  useEffect(() => {
    if (availableTypes.length === 0) return
    if (!availableTypes.some((item) => item.hardware_type === selected)) {
      setSelected(availableTypes[0].hardware_type)
    }
  }, [availableTypes, selected])

  const rows = useMemo(
    () => cohorts.filter((row) => row.hardware_type === selected),
    [cohorts, selected],
  )
  const data = useMemo(() => bucketCohorts(rows), [rows])
  const row = results.find((item) => item.hardware_type === selected)

  if (data.length === 0) {
    return (
      <Card title="Filo Yaş Kohortu Analizi">
        <EmptyState title="Gösterilecek kohort verisi yok." />
      </Card>
    )
  }

  // En çok arıza üreten kohort — yorum cümlesi için.
  const topBucket = data.reduce((best, current) =>
    current.expected_failures > best.expected_failures ? current : best,
  )
  const totalExpected = data.reduce((sum, bucket) => sum + bucket.expected_failures, 0)

  return (
    <Card
      title="Filo Yaş Kohortu Analizi"
      subtitle="Beklenen arızanın filonun hangi yaş gruplarından kaynaklandığını gösterir."
      actions={
        <select
          value={selected}
          onChange={(event) => setSelected(event.target.value)}
          aria-label="Donanım türü seçin"
          className="cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700"
        >
          {availableTypes.map((item) => (
            <option key={item.hardware_type} value={item.hardware_type}>
              {item.display_name}
            </option>
          ))}
        </select>
      }
    >
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 12, bottom: 24, left: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis
              dataKey="age_label"
              tick={{ fontSize: 10, fill: '#64748b' }}
              interval="preserveStartEnd"
              label={{
                value: 'Cihaz Yaşı Aralığı (ay)',
                position: 'insideBottom',
                offset: -12,
                style: { fontSize: 11, fill: '#64748b' },
              }}
            />
            <YAxis
              yAxisId="left"
              tick={{ fontSize: 11, fill: '#64748b' }}
              label={{
                value: 'Cihaz adedi',
                angle: -90,
                position: 'insideLeft',
                style: { fontSize: 11, fill: '#64748b', textAnchor: 'middle' },
              }}
              width={58}
            />
            <YAxis
              yAxisId="right"
              orientation="right"
              tick={{ fontSize: 11, fill: '#64748b' }}
              label={{
                value: 'Beklenen arıza',
                angle: 90,
                position: 'insideRight',
                style: { fontSize: 11, fill: '#64748b', textAnchor: 'middle' },
              }}
              width={58}
            />
            <Tooltip
              formatter={(value: number, name: string) => [formatDecimal(value), name]}
              labelFormatter={(label: string) => `Yaş: ${label} ay`}
              contentStyle={{
                fontSize: 12,
                borderRadius: 8,
                border: '1px solid #e2e8f0',
                boxShadow: '0 4px 12px rgb(15 23 42 / 0.08)',
              }}
            />
            <Legend wrapperStyle={{ paddingTop: 8, fontSize: 12 }} />

            <Bar
              yAxisId="left"
              dataKey="quantity"
              name="Cihaz adedi"
              fill="var(--color-brand-200)"
              radius={[3, 3, 0, 0]}
              isAnimationActive={false}
            />
            <Line
              yAxisId="right"
              type="monotone"
              dataKey="expected_failures"
              name="Beklenen arıza"
              stroke="var(--color-critical-500)"
              strokeWidth={2.25}
              dot={false}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <p className="mt-4 rounded-lg bg-slate-50 px-3 py-2.5 text-xs leading-relaxed text-slate-600">
        <span className="font-medium text-slate-700">Yorum:</span> {topBucket.age_label} aylık
        kohort {formatInteger(topBucket.quantity)} cihaz içeriyor ve tek başına toplam beklenen
        arızanın {formatPercent(topBucket.expected_failures / Math.max(totalExpected, 1e-9))}
        'ini üretiyor
        {row && (
          <>
            {' '}
            (bu türün filo ortalaması {formatDecimal(row.mean_fleet_age_months)} ay, Weibull
            şekil parametresi k = {row.weibull_shape_k.toFixed(2)})
          </>
        )}
        .
      </p>
    </Card>
  )
}
