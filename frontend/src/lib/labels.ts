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

/**
 * Hesaplama motorları ve ne zaman seçilecekleri. Kategori oluşturulan iki
 * yerde de (Kategori & Bölge, Yeni Ürün Ekle) aynı liste kullanılıyor —
 * ikisi ayrı ayrı tanımlansaydı biri güncellenip diğeri unutulabilirdi.
 */
export const POLICY_OPTIONS: Array<{
  value: 'WEIBULL_EOQ' | 'NEWSVENDOR_FEFO' | 'EOQ_PERIODIC' | 'MINMAX_CRITICAL' | 'MRP_LITE'
  label: string
  hint: string
}> = [
  {
    value: 'WEIBULL_EOQ',
    label: 'Weibull + EOQ',
    hint: 'Talep bir arıza sürecidir; cihaz yaşlandıkça değişir (donanım, elektronik).',
  },
  {
    value: 'NEWSVENDOR_FEFO',
    label: 'Newsvendor + FEFO',
    hint: 'Elde kalan stok değersizleşir; raf ömrü kısıtı var (gıda).',
  },
  {
    value: 'EOQ_PERIODIC',
    label: 'EOQ + periyodik gözden geçirme',
    hint: 'Yavaş devreden kalem; sürekli izlemenin idari maliyeti faydasından yüksek.',
  },
  {
    value: 'MINMAX_CRITICAL',
    label: 'Min-Max (kritik)',
    hint: 'Ucuz ama yokluğu operasyonu durdurur; bulunabilirlik maliyetin önünde (KKD).',
  },
  {
    value: 'MRP_LITE',
    label: 'Proje bazlı MRP',
    hint: 'Düzensiz, patlamalı talep; ortalama hiçbir ayda gerçekleşmez (inşaat).',
  },
]

/** Bu motorlar sabit takvimde gözden geçirilir; aralık girilmesi gerekir. */
export const PERIODIC_POLICIES: string[] = ['EOQ_PERIODIC', 'NEWSVENDOR_FEFO', 'MRP_LITE']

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

// ---------------------------------------------------------------------------
// Talep (ticket) görsel dili
// ---------------------------------------------------------------------------

/**
 * Aciliyet rozetleri. Renkler semantik: kritik = kırmızı, düşük = nötr.
 * Aynı skalayı durum rozetlerinde KULLANMIYORUZ — ikisi farklı eksen.
 */
export const URGENCY_BADGE: Record<string, string> = {
  CRITICAL: 'bg-critical-500 text-white',
  HIGH: 'bg-critical-50 text-critical-700 ring-1 ring-critical-200',
  NORMAL: 'bg-slate-100 text-slate-600 ring-1 ring-slate-200',
  LOW: 'bg-slate-50 text-slate-500 ring-1 ring-slate-200',
}

/** Durum rozetleri — iş akışındaki konumu gösterir, aciliyeti değil. */
export const TICKET_STATUS_BADGE: Record<string, string> = {
  OPEN: 'bg-caution-50 text-caution-700 ring-1 ring-caution-200',
  IN_REVIEW: 'bg-brand-50 text-brand-700 ring-1 ring-brand-200',
  ORDERED: 'bg-healthy-50 text-healthy-700 ring-1 ring-healthy-200',
  RESOLVED: 'bg-healthy-50 text-healthy-700 ring-1 ring-healthy-200',
  REJECTED: 'bg-slate-100 text-slate-600 ring-1 ring-slate-200',
  CLOSED: 'bg-slate-100 text-slate-500 ring-1 ring-slate-200',
}

export const TICKET_TYPE_ICON_HINT: Record<string, string> = {
  STOCK_SHORTAGE: 'Stok seviyesi düştü veya tükendi',
  NEW_REQUEST: 'Daha önce bulundurulmayan bir malzeme isteniyor',
  FAULT_REPORT: 'Bir cihaz arızalandı; yedek parça gerekebilir',
  QUALITY_ISSUE: 'Gelen malzemede kalite/uygunluk sorunu var',
}

export const USER_STATUS_BADGE: Record<string, string> = {
  PENDING: 'bg-caution-50 text-caution-700 ring-1 ring-caution-200',
  ACTIVE: 'bg-healthy-50 text-healthy-700 ring-1 ring-healthy-200',
  REJECTED: 'bg-critical-50 text-critical-700 ring-1 ring-critical-200',
  SUSPENDED: 'bg-slate-100 text-slate-600 ring-1 ring-slate-200',
}

/** Sipariş Geçmişi tablosundaki durum rozetleri — yalnızca uç durumlar. */
export const ORDER_STATUS_BADGE: Record<string, string> = {
  RECEIVED: 'bg-healthy-50 text-healthy-700 ring-1 ring-healthy-200',
  CANCELLED: 'bg-slate-100 text-slate-500 ring-1 ring-slate-200',
}

export const ROLE_BADGE: Record<string, string> = {
  SUPER_ADMIN: 'bg-brand-600 text-white',
  SITE_ADMIN: 'bg-brand-100 text-brand-800',
  USER: 'bg-slate-100 text-slate-700',
  VIEWER: 'bg-slate-50 text-slate-500',
}

/**
 * Saat cinsinden süreyi okunabilir hale getirir: 3,5 → "3,5 saat",
 * 50 → "2 gün", 0,2 → "12 dakika".
 */
export function formatDuration(hours: number | null): string {
  if (hours === null || Number.isNaN(hours)) return '—'
  if (hours < 1) return `${Math.round(hours * 60)} dakika`
  if (hours < 48) return `${hours.toLocaleString('tr-TR', { maximumFractionDigits: 1 })} saat`
  return `${Math.round(hours / 24)} gün`
}
