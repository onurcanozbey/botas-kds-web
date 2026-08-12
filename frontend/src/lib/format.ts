/**
 * Biçimlendirme ve Görsel Eşleme Yardımcıları
 * =============================================
 *
 * Sayılar Türkçe yerel ayarıyla (binlik ayracı '.', ondalık ',') biçimlenir.
 * Formatter nesneleri modül düzeyinde bir kez oluşturulur; Intl.NumberFormat
 * kurulumu pahalı olduğundan her render'da yeniden yaratılması istenmez.
 */

import type { StockStatus } from '../types'

const LOCALE = 'tr-TR'

const integerFormatter = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 })

const decimalFormatter = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

const preciseFormatter = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const currencyFormatter = new Intl.NumberFormat(LOCALE, {
  style: 'currency',
  currency: 'TRY',
  maximumFractionDigits: 0,
})

const percentFormatter = new Intl.NumberFormat(LOCALE, {
  style: 'percent',
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
})

/** Tam sayı: 1.234 */
export const formatInteger = (value: number): string => integerFormatter.format(value)

/** Tek ondalıklı: 1.234,5 */
export const formatDecimal = (value: number): string => decimalFormatter.format(value)

/** İki ondalıklı: 1.234,56 */
export const formatPrecise = (value: number): string => preciseFormatter.format(value)

/** Para birimi: ₺1.234 */
export const formatCurrency = (value: number): string => currencyFormatter.format(value)

/** Oran -> yüzde: 0.95 -> %95 */
export const formatPercent = (value: number): string => percentFormatter.format(value)

/**
 * Büyük tutarları kısaltır: 1.250.000 -> 1,3 Mn ₺
 * KPI kartlarında dar alana sığdırmak için kullanılır.
 */
export function formatCompactCurrency(value: number): string {
  if (Math.abs(value) >= 1_000_000) {
    return `${decimalFormatter.format(value / 1_000_000)} Mn ₺`
  }
  if (Math.abs(value) >= 10_000) {
    return `${integerFormatter.format(Math.round(value / 1000))} B ₺`
  }
  return currencyFormatter.format(value)
}

/** Grafik eksenlerinde kısa etiket: 12.500 -> 12,5B */
export function formatAxisNumber(value: number): string {
  if (Math.abs(value) >= 1_000_000) return `${decimalFormatter.format(value / 1_000_000)}M`
  if (Math.abs(value) >= 1000) return `${decimalFormatter.format(value / 1000)}B`
  if (Math.abs(value) >= 10) return integerFormatter.format(value)
  return decimalFormatter.format(value)
}

// ---------------------------------------------------------------------------
// Stok durumu görsel eşlemesi
// ---------------------------------------------------------------------------

export interface StatusPresentation {
  label: string
  /** Rozet (badge) için Tailwind sınıfları */
  badgeClass: string
  /** Tablo satırını vurgulamak için arka plan sınıfı */
  rowClass: string
  description: string
}

export const STATUS_PRESENTATION: Record<StockStatus, StatusPresentation> = {
  REORDER: {
    label: 'Sipariş Tetiklenmeli',
    badgeClass: 'bg-critical-50 text-critical-700 ring-1 ring-critical-200',
    rowClass: 'bg-critical-50/60',
    description: 'Mevcut stok, yeniden sipariş noktasının altında.',
  },
  WARNING: {
    label: 'Sınırda',
    badgeClass: 'bg-caution-50 text-caution-700 ring-1 ring-caution-200',
    rowClass: 'bg-caution-50/50',
    description: 'Stok, yeniden sipariş noktasının hemen üzerinde (%25 bandı).',
  },
  OK: {
    label: 'Stok Yeterli',
    badgeClass: 'bg-healthy-50 text-healthy-700 ring-1 ring-healthy-200',
    rowClass: '',
    description: 'Mevcut stok, yeniden sipariş noktasının rahatça üzerinde.',
  },
  UNKNOWN: {
    label: 'Stok Bilinmiyor',
    badgeClass: 'bg-slate-100 text-slate-600 ring-1 ring-slate-200',
    rowClass: '',
    description: 'Mevcut stok bilgisi verilmediği için durum belirlenemedi.',
  },
}

/** Grafiklerde donanım türlerine sırayla atanacak renk paleti. */
export const SERIES_COLORS = [
  'var(--color-series-1)',
  'var(--color-series-2)',
  'var(--color-series-3)',
  'var(--color-series-4)',
  'var(--color-series-5)',
  'var(--color-series-6)',
] as const

export const seriesColor = (index: number): string =>
  SERIES_COLORS[index % SERIES_COLORS.length]

/**
 * Weibull şekil parametresini mühendislik diline çevirir.
 * k < 1 azalan (erken dönem), k ≈ 1 sabit (rastgele), k > 1 artan (aşınma).
 */
export function describeShape(k: number): { label: string; hint: string } {
  if (k < 0.95) {
    return {
      label: 'Azalan arıza hızı',
      hint: 'Erken dönem arızaları baskın (infant mortality); cihaz yaşlandıkça risk düşüyor.',
    }
  }
  if (k <= 1.05) {
    return {
      label: 'Sabit arıza hızı',
      hint: 'Arızalar rastgele; yaşla birlikte anlamlı bir değişim yok (üstel dağılıma yakın).',
    }
  }
  if (k < 2) {
    return {
      label: 'Hafif artan arıza hızı',
      hint: 'Aşınma etkisi başlamış; yedek parça ihtiyacı zamanla yavaşça artıyor.',
    }
  }
  return {
    label: 'Belirgin aşınma',
    hint: 'Arıza hızı yaşla hızla artıyor; yaşlanan kohortlar öncelikli izlenmeli.',
  }
}
