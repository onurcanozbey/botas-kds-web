/**
 * Yeni Ürün (Katalog Kalemi) Formu
 * ==================================
 *
 * Kalem, sistemin hesap yaptığı en küçük birim. Formdaki alanların hepsi
 * doğrudan bir hesaba girer — bu yüzden her birinin yanında ne işe yaradığı
 * yazıyor; "sipariş maliyeti" gibi bir alanı boş tahminle doldurmak, EOQ'nun
 * sonucunu sessizce bozar.
 *
 * **Kategori seçimi motoru belirler.** Seçilen kategorinin hesaplama motoru
 * formda gösterilir; kullanıcı kalemi eklemeden önce hangi matematiğe
 * gireceğini görür.
 *
 * Weibull parametreleri BURADA sorulmaz: onlar arıza geçmişinden kestirilir,
 * elle girilecek değerler değildir. Raf ömrü yalnızca bozulabilir kategoriler
 * için anlamlı olduğundan isteğe bağlı bırakıldı.
 */

import { useMemo, useState } from 'react'
import { PackagePlus } from 'lucide-react'
import { POLICY_BADGE } from '../lib/labels'
import type { CatalogItemCreate, CategoryInfo, CriticalityClass } from '../types'
import { Spinner } from './ui'

interface CatalogItemFormProps {
  categories: CategoryInfo[]
  pending: boolean
  onSubmit: (payload: CatalogItemCreate) => Promise<boolean>
  onCancel: () => void
}

const CRITICALITY_OPTIONS: Array<{
  value: CriticalityClass
  label: string
  hint: string
}> = [
  {
    value: 'VITAL',
    label: 'Hayati',
    hint: 'Yokluğu operasyonu durdurur. EOQ tabanlı kategorilerde politika Min-Max’a yükseltilir.',
  },
  {
    value: 'ESSENTIAL',
    label: 'Gerekli',
    hint: 'Yokluğu verimi düşürür ama işi durdurmaz.',
  },
  {
    value: 'DESIRABLE',
    label: 'Arzu edilir',
    hint: 'Konfor veya iyileştirme kalemi.',
  },
]

interface FormState {
  code: string
  display_name: string
  category: string
  subcategory: string
  unit_cost_try: string
  holding_cost_rate: string
  order_cost_try: string
  lead_time_days: string
  lead_time_std_days: string
  shelf_life_days: string
  criticality_class: CriticalityClass
}

const EMPTY: FormState = {
  code: '',
  display_name: '',
  category: '',
  subcategory: '',
  unit_cost_try: '',
  holding_cost_rate: '0.20',
  order_cost_try: '',
  lead_time_days: '',
  lead_time_std_days: '',
  shelf_life_days: '',
  criticality_class: 'ESSENTIAL',
}

export function CatalogItemForm({
  categories,
  pending,
  onSubmit,
  onCancel,
}: CatalogItemFormProps) {
  const active = useMemo(() => categories.filter((c) => c.is_active), [categories])
  const [form, setForm] = useState<FormState>({
    ...EMPTY,
    category: active[0]?.category ?? '',
  })

  const selected = active.find((c) => c.category === form.category)

  const positive = (value: string) => Number(value) > 0
  const canSubmit =
    !pending &&
    form.code.trim().length >= 2 &&
    form.display_name.trim().length >= 2 &&
    form.category !== '' &&
    positive(form.unit_cost_try) &&
    positive(form.holding_cost_rate) &&
    Number(form.order_cost_try) >= 0 &&
    Number(form.lead_time_days) >= 0

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!canSubmit) return

    const ok = await onSubmit({
      code: form.code.trim(),
      display_name: form.display_name.trim(),
      category: form.category,
      subcategory: form.subcategory.trim() || null,
      item: null,
      unit_cost_try: Number(form.unit_cost_try),
      holding_cost_rate: Number(form.holding_cost_rate),
      order_cost_try: Number(form.order_cost_try),
      lead_time_days: Number(form.lead_time_days),
      lead_time_std_days: Number(form.lead_time_std_days) || 0,
      // Boş bırakılırsa kategorinin varsayılanı kullanılır.
      demand_model_type: null,
      shelf_life_days: Number(form.shelf_life_days) || null,
      criticality_class: form.criticality_class,
    })
    if (ok) setForm({ ...EMPTY, category: active[0]?.category ?? '' })
  }

  if (active.length === 0) {
    return (
      <p className="text-sm text-slate-500">
        Ürün eklemek için önce en az bir etkin kategori tanımlamalısınız.
      </p>
    )
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-4 rounded-lg bg-slate-50 p-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <div>
          <label htmlFor="i-code" className="mb-1 block text-sm font-medium text-slate-700">
            Ürün kodu <span className="text-critical-500">*</span>
          </label>
          <input
            id="i-code"
            required
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })}
            placeholder="UPS_Batarya"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
          />
        </div>

        <div>
          <label htmlFor="i-name" className="mb-1 block text-sm font-medium text-slate-700">
            Ürün adı <span className="text-critical-500">*</span>
          </label>
          <input
            id="i-name"
            required
            value={form.display_name}
            onChange={(e) => setForm({ ...form, display_name: e.target.value })}
            placeholder="UPS Bataryası"
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
        </div>

        <div>
          <label
            htmlFor="i-category"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Kategori <span className="text-critical-500">*</span>
          </label>
          <select
            id="i-category"
            value={form.category}
            onChange={(e) => setForm({ ...form, category: e.target.value })}
            className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {active.map((category) => (
              <option key={category.category} value={category.category}>
                {category.label}
              </option>
            ))}
          </select>
          {selected && (
            <p className="mt-1.5">
              <span
                title={selected.policy_rationale}
                className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                  POLICY_BADGE[selected.policy] ?? ''
                }`}
              >
                {selected.policy_label}
              </span>
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="i-unitcost"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Birim maliyet (TL) <span className="text-critical-500">*</span>
          </label>
          <input
            id="i-unitcost"
            type="number"
            min={0}
            step="any"
            required
            value={form.unit_cost_try}
            onChange={(e) => setForm({ ...form, unit_cost_try: e.target.value })}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
          <p className="mt-1 text-xs text-slate-500">ABC sınıflandırmasına girer.</p>
        </div>

        <div>
          <label
            htmlFor="i-holding"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Elde tutma oranı <span className="text-critical-500">*</span>
          </label>
          <input
            id="i-holding"
            type="number"
            min={0}
            max={5}
            step="0.01"
            required
            value={form.holding_cost_rate}
            onChange={(e) => setForm({ ...form, holding_cost_rate: e.target.value })}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
          <p className="mt-1 text-xs text-slate-500">
            Yıllık oran (0,20 = %20). EOQ’nun paydası.
          </p>
        </div>

        <div>
          <label
            htmlFor="i-ordercost"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Sipariş maliyeti (TL) <span className="text-critical-500">*</span>
          </label>
          <input
            id="i-ordercost"
            type="number"
            min={0}
            step="any"
            required
            value={form.order_cost_try}
            onChange={(e) => setForm({ ...form, order_cost_try: e.target.value })}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
          <p className="mt-1 text-xs text-slate-500">
            Sipariş başına sabit maliyet; miktardan bağımsız.
          </p>
        </div>

        <div>
          <label htmlFor="i-lead" className="mb-1 block text-sm font-medium text-slate-700">
            Tedarik süresi (gün) <span className="text-critical-500">*</span>
          </label>
          <input
            id="i-lead"
            type="number"
            min={0}
            step="any"
            required
            value={form.lead_time_days}
            onChange={(e) => setForm({ ...form, lead_time_days: e.target.value })}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
        </div>

        <div>
          <label
            htmlFor="i-leadstd"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Tedarik süresi sapması (gün)
          </label>
          <input
            id="i-leadstd"
            type="number"
            min={0}
            step="any"
            value={form.lead_time_std_days}
            onChange={(e) => setForm({ ...form, lead_time_std_days: e.target.value })}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
          <p className="mt-1 text-xs text-slate-500">
            Boş bırakılırsa ortalamanın %25’i varsayılır; sıfır saymak güvenlik
            stokunu sistematik olarak düşük hesaplardı.
          </p>
        </div>

        <div>
          <label
            htmlFor="i-shelf"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Raf ömrü (gün)
          </label>
          <input
            id="i-shelf"
            type="number"
            min={1}
            value={form.shelf_life_days}
            onChange={(e) => setForm({ ...form, shelf_life_days: e.target.value })}
            className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
          <p className="mt-1 text-xs text-slate-500">Yalnızca bozulabilir kalemlerde.</p>
        </div>

        <div>
          <label
            htmlFor="i-criticality"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Kritiklik (VED)
          </label>
          <select
            id="i-criticality"
            value={form.criticality_class}
            onChange={(e) =>
              setForm({ ...form, criticality_class: e.target.value as CriticalityClass })
            }
            className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
          >
            {CRITICALITY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
          <p className="mt-1 text-xs text-slate-500">
            {CRITICALITY_OPTIONS.find((c) => c.value === form.criticality_class)?.hint}
          </p>
        </div>

        <div>
          <label
            htmlFor="i-subcategory"
            className="mb-1 block text-sm font-medium text-slate-700"
          >
            Alt kategori
          </label>
          <input
            id="i-subcategory"
            value={form.subcategory}
            onChange={(e) => setForm({ ...form, subcategory: e.target.value })}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
          />
        </div>
      </div>

      <div className="flex gap-2">
        <button type="submit" disabled={!canSubmit} className="btn-primary">
          {pending ? <Spinner /> : <PackagePlus className="size-4" aria-hidden="true" />}
          Ürünü ekle
        </button>
        <button type="button" onClick={onCancel} className="btn-secondary">
          Vazgeç
        </button>
      </div>
    </form>
  )
}
