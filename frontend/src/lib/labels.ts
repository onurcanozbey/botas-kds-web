/**
 * v2 Etiket ve Rozet Eşlemeleri
 * ===============================
 *
 * ABC ve VED rozetlerinin görsel dili. Backend Türkçe etiketleri zaten
 * gönderiyor; burada yalnızca RENK/BİÇİM kararları var.
 *
 * Renk seçimi bilinçli: ABC parasal önemi ölçtüğü için nötr (gri tonları
 * + mavi vurgu), VED ise operasyonel riski ölçtüğü için semantik (kırmızı
 * = hayati). Aynı renk skalasını iki farklı eksende kullanmak, "A sınıfı =
 * tehlikeli" gibi yanlış bir okuma üretirdi.
 */

import type { AbcClass, CriticalityClass } from '../types'

export const ABC_BADGE: Record<AbcClass, string> = {
  A: 'bg-brand-600 text-white',
  B: 'bg-brand-100 text-brand-800',
  C: 'bg-slate-100 text-slate-600',
}

export const ABC_DESCRIPTION: Record<AbcClass, string> = {
  A: 'Yıllık kullanım değerinin ilk %80’i — sıkı takip',
  B: 'Sonraki %15 — orta düzey kontrol',
  C: 'Son %5 — gevşek kontrol',
}

export const VED_BADGE: Record<CriticalityClass, string> = {
  VITAL: 'bg-critical-50 text-critical-700 ring-1 ring-critical-200',
  ESSENTIAL: 'bg-caution-50 text-caution-700 ring-1 ring-caution-200',
  DESIRABLE: 'bg-slate-100 text-slate-600 ring-1 ring-slate-200',
}

export const VED_DESCRIPTION: Record<CriticalityClass, string> = {
  VITAL: 'Hayati — yokluğu operasyonu durdurur',
  ESSENTIAL: 'Gerekli — yokluğu verimi düşürür',
  DESIRABLE: 'Arzu edilir — konfor/iyileştirme kalemi',
}

export const PRIORITY_BADGE: Record<number, string> = {
  1: 'bg-critical-50 text-critical-700',
  2: 'bg-caution-50 text-caution-700',
  3: 'bg-slate-100 text-slate-600',
}

/** Politika kodlarına kısa renk ataması (rozet ve grafik serileri için). */
export const POLICY_BADGE: Record<string, string> = {
  WEIBULL_EOQ: 'bg-brand-50 text-brand-700 ring-1 ring-brand-200',
  NEWSVENDOR_FEFO: 'bg-healthy-50 text-healthy-700 ring-1 ring-healthy-200',
  EOQ_PERIODIC: 'bg-slate-100 text-slate-700 ring-1 ring-slate-200',
  MINMAX_CRITICAL: 'bg-critical-50 text-critical-700 ring-1 ring-critical-200',
  MRP_LITE: 'bg-caution-50 text-caution-700 ring-1 ring-caution-200',
}

export const ROOT_CAUSE_COLOR: Record<string, string> = {
  INSAN: 'var(--color-series-1)',
  YONTEM: 'var(--color-series-2)',
  MALZEME: 'var(--color-series-3)',
  MAKINE: 'var(--color-series-4)',
  OLCUM: 'var(--color-series-5)',
}

export const CATEGORY_ICON_COLOR: Record<string, string> = {
  IT_Donanim: 'var(--color-series-1)',
  PC_Parcalari: 'var(--color-series-2)',
  Elektronik: 'var(--color-series-3)',
  Gida: 'var(--color-series-4)',
  Mobilya: 'var(--color-series-5)',
  PPE: 'var(--color-critical-500)',
  Insaat_Malzemeleri: 'var(--color-series-6)',
}

/** Tarihi Türkçe kısa biçimde gösterir. */
export function formatDateTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('tr-TR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}
