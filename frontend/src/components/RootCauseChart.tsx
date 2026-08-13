/**
 * Kök Neden Pareto Grafiği
 * ==========================
 *
 * Klasik Pareto: çubuklar frekansa göre azalan sırada, üzerine kümülatif
 * yüzde eğrisi. %80 çizgisi "hayati azınlığı" işaretler — soldaki birkaç
 * kök neden olayların çoğunu açıklıyorsa, iyileştirme çabası oraya
 * yoğunlaşmalıdır.
 *
 * Mevcut grafik desenini izler: backend yalnızca sayısal seri döndürür,
 * çizimi burada recharts yapar.
 */

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { ParetoResponse } from '../types'
import { formatInteger, formatPercent } from '../lib/format'
import { Card, EmptyState } from './ui'

const VITAL_FEW_THRESHOLD = 0.8

export function RootCauseChart({ pareto }: { pareto: ParetoResponse }) {
  if (pareto.total_events === 0) {
    return (
      <Card
        title="Kök Neden Pareto Analizi"
        subtitle="Stoksuz kalma ve gecikme olaylarının Ishikawa kategorilerine dağılımı."
      >
        <EmptyState
          title="Henüz olay kaydı yok."
          description="Aşağıdaki formdan stoksuz kalma, gecikme veya kalite olaylarını kaydettikçe Pareto dağılımı burada oluşacak."
        />
      </Card>
    )
  }

  const data = pareto.bars.map((bar) => ({
    ...bar,
    cumulative_percent: bar.cumulative_share * 100,
  }))

  return (
    <Card
      title="Kök Neden Pareto Analizi"
      subtitle={`${formatInteger(pareto.total_events)} olay, Ishikawa (balık kılçığı) kategorilerine göre.`}
    >
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 20, left: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 11, fill: '#64748b' }}
              label={{
                value: 'Kök Neden Kategorisi',
                position: 'insideBottom',
                offset: -10,
                style: { fontSize: 11, fill: '#64748b' },
              }}
            />
            <YAxis
              yAxisId="left"
              tick={{ fontSize: 11, fill: '#64748b' }}
              allowDecimals={false}
              label={{
                value: 'Olay sayısı',
                angle: -90,
                position: 'insideLeft',
                style: { fontSize: 11, fill: '#64748b', textAnchor: 'middle' },
              }}
              width={54}
            />
            <YAxis
              yAxisId="right"
              orientation="right"
              domain={[0, 100]}
              tick={{ fontSize: 11, fill: '#64748b' }}
              tickFormatter={(value: number) => `%${value}`}
              width={48}
            />
            <Tooltip
              formatter={(value: number, name: string) =>
                name === 'Kümülatif'
                  ? [`%${value.toFixed(1)}`, name]
                  : [formatInteger(value), name]
              }
              contentStyle={{
                fontSize: 12,
                borderRadius: 8,
                border: '1px solid #e2e8f0',
                boxShadow: '0 4px 12px rgb(15 23 42 / 0.08)',
              }}
            />
            <Legend wrapperStyle={{ paddingTop: 8, fontSize: 12 }} />

            {/* %80 çizgisi — hayati azınlık sınırı */}
            <ReferenceLine
              yAxisId="right"
              y={VITAL_FEW_THRESHOLD * 100}
              stroke="var(--color-critical-500)"
              strokeDasharray="4 4"
              label={{
                value: '%80',
                position: 'right',
                style: { fontSize: 10, fill: 'var(--color-critical-600)', fontWeight: 600 },
              }}
            />

            <Bar
              yAxisId="left"
              dataKey="count"
              name="Olay sayısı"
              fill="var(--color-brand-500)"
              radius={[3, 3, 0, 0]}
              isAnimationActive={false}
            />
            <Line
              yAxisId="right"
              type="monotone"
              dataKey="cumulative_percent"
              name="Kümülatif"
              stroke="var(--color-series-2)"
              strokeWidth={2.25}
              dot={{ r: 3 }}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="mt-4 space-y-2">
        <p className="rounded-lg bg-slate-50 px-3 py-2.5 text-xs leading-relaxed text-slate-600">
          <span className="font-medium text-slate-700">Yorum:</span>{' '}
          {pareto.vital_few.length === 1 ? (
            <>
              Olayların çoğunluğu tek bir kök nedenden kaynaklanıyor:{' '}
              <strong>
                {pareto.bars.find((b) => b.root_cause === pareto.vital_few[0])?.label}
              </strong>
              . İyileştirme çabası öncelikle buraya yoğunlaşmalı.
            </>
          ) : (
            <>
              Olayların yaklaşık %80’i{' '}
              <strong>
                {pareto.vital_few
                  .map((cause) => pareto.bars.find((b) => b.root_cause === cause)?.label)
                  .filter(Boolean)
                  .join(', ')}
              </strong>{' '}
              kategorilerinden kaynaklanıyor ({pareto.vital_few.length} kategori /{' '}
              {pareto.bars.length} kategori içinde). Bu “hayati azınlık”, iyileştirme
              önceliğini belirler.
            </>
          )}
        </p>

        {Object.keys(pareto.by_event_type).length > 0 && (
          <div className="flex flex-wrap gap-2">
            {Object.entries(pareto.by_event_type).map(([label, count]) => (
              <span
                key={label}
                className="rounded-full bg-slate-100 px-2.5 py-1 text-xs text-slate-600"
              >
                {label}: <span className="tabular font-medium">{formatInteger(count)}</span>
              </span>
            ))}
          </div>
        )}
      </div>
    </Card>
  )
}

/** Pareto çubuklarının pay dökümünü küçük bir liste olarak gösterir. */
export function RootCauseBreakdown({ pareto }: { pareto: ParetoResponse }) {
  if (pareto.total_events === 0) return null

  return (
    <Card title="Kategori Dökümü" subtitle="Her kök nedenin toplam içindeki payı.">
      <ul className="space-y-2">
        {pareto.bars.map((bar) => {
          const isVital = pareto.vital_few.includes(bar.root_cause)
          return (
            <li key={bar.root_cause}>
              <div className="mb-1 flex items-center justify-between gap-3 text-xs">
                <span
                  className={
                    isVital ? 'font-medium text-slate-900' : 'text-slate-600'
                  }
                >
                  {bar.label}
                  {isVital && (
                    <span className="ml-1.5 text-[10px] text-critical-600">
                      hayati azınlık
                    </span>
                  )}
                </span>
                <span className="tabular text-slate-700">
                  {formatInteger(bar.count)} · {formatPercent(bar.share)}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full ${
                    isVital ? 'bg-critical-500' : 'bg-slate-300'
                  }`}
                  style={{ width: `${Math.max(bar.share * 100, 1)}%` }}
                />
              </div>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
