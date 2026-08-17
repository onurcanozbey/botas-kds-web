/**
 * Yeni Ürün Ekle
 * ================
 *
 * Kategori & Bölge ve Katalog & Parametre sayfaları ürün eklemeyi ayrı ayrı
 * ele alıyordu: yeni bir kategori önce "Kategori & Bölge"de açılıp, sonra
 * "Katalog & Parametre"ye geçip ürün orada eklenmeliydi. Kategorisi henüz
 * hiç var olmayan bir ürünü tek oturumda tanımlamak iki sayfa arasında
 * gidip gelmeyi gerektiriyordu.
 *
 * Bu sayfa ikisini birleştirir: aynı formda hem YENİ bir kategori hem de o
 * kategoriye bağlı ilk ürün sıfırdan girilebilir — ya da mevcut bir
 * kategori seçilip yalnızca ürün eklenebilir. İkisi de doğrudan veritabanına
 * yeni kayıt olarak işlenir (bkz. `POST /api/categories`, `POST /api/catalog`).
 *
 * **Sıralı iki istek, tek işlem değil.** Sunucuda kategori+ürünü tek
 * seferde açan birleşik bir uç nokta yok; bu sayfa önce kategoriyi açar,
 * başarılı olursa ürünü ekler. Ürün adımı başarısız olursa (örn. ürün kodu
 * çakışması) kategori zaten oluşmuş olur — bu durumda form "var olan
 * kategori" moduna geçip yeni kategoriyi seçili bırakır, böylece kullanıcı
 * kategoriyi ikinci kez oluşturmaya çalışıp "zaten var" hatası almaz.
 */

import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, Layers, PackagePlus } from 'lucide-react'
import {
  createCatalogItem,
  createCategory,
  fetchCategories,
  toErrorMessage,
} from '../api/client'
import { Card, ErrorBanner, Spinner } from '../components/ui'
import { PERIODIC_POLICIES, POLICY_BADGE, POLICY_OPTIONS } from '../lib/labels'
import { useCatalogStore } from '../store/useCatalogStore'
import type {
  CategoryInfo,
  CriticalityClass,
  DemandModelCode,
  InventoryPolicyCode,
} from '../types'

type CategoryMode = 'new' | 'existing'

interface CategoryFormState {
  category: string
  label: string
  policy: InventoryPolicyCode
  default_demand_model: DemandModelCode
  review_period_days: string
}

const EMPTY_CATEGORY: CategoryFormState = {
  category: '',
  label: '',
  policy: 'WEIBULL_EOQ',
  default_demand_model: 'MOVING_AVERAGE',
  review_period_days: '',
}

const CRITICALITY_OPTIONS: Array<{ value: CriticalityClass; label: string; hint: string }> = [
  {
    value: 'VITAL',
    label: 'Hayati',
    hint: 'Yokluğu operasyonu durdurur. EOQ tabanlı kategorilerde politika Min-Max’a yükseltilir.',
  },
  { value: 'ESSENTIAL', label: 'Gerekli', hint: 'Yokluğu verimi düşürür ama işi durdurmaz.' },
  { value: 'DESIRABLE', label: 'Arzu edilir', hint: 'Konfor veya iyileştirme kalemi.' },
]

interface ProductFormState {
  code: string
  display_name: string
  subcategory: string
  unit_cost_try: string
  holding_cost_rate: string
  order_cost_try: string
  lead_time_days: string
  lead_time_std_days: string
  shelf_life_days: string
  criticality_class: CriticalityClass
}

const EMPTY_PRODUCT: ProductFormState = {
  code: '',
  display_name: '',
  subcategory: '',
  unit_cost_try: '',
  holding_cost_rate: '0.20',
  order_cost_try: '',
  lead_time_days: '',
  lead_time_std_days: '',
  shelf_life_days: '',
  criticality_class: 'ESSENTIAL',
}

export function NewProductPage() {
  const reloadReference = useCatalogStore((state) => state.loadReference)

  const [categories, setCategories] = useState<CategoryInfo[]>([])
  const [loadingCategories, setLoadingCategories] = useState(true)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  // Bu sayfanın var oluş sebebi kategoriyi de sıfırdan girebilmek olduğu
  // için varsayılan mod "Yeni kategori". "Var olan" yalnızca ikinci bir
  // ürünü aynı kategoriye eklerken ya da ürün adımı başarısız olup kategori
  // zaten oluştuğunda devreye giriyor.
  const [categoryMode, setCategoryMode] = useState<CategoryMode>('new')
  const [existingCategory, setExistingCategory] = useState('')
  const [categoryForm, setCategoryForm] = useState<CategoryFormState>(EMPTY_CATEGORY)
  const [productForm, setProductForm] = useState<ProductFormState>(EMPTY_PRODUCT)

  const loadCategories = () => {
    setLoadingCategories(true)
    fetchCategories()
      .then((list) => {
        setCategories(list)
        setExistingCategory((current) => current || list[0]?.category || '')
      })
      .catch((caught) => setError(toErrorMessage(caught)))
      .finally(() => setLoadingCategories(false))
  }

  useEffect(loadCategories, [])

  const active = useMemo(() => categories.filter((c) => c.is_active), [categories])
  const selectedExisting = active.find((c) => c.category === existingCategory)

  const periodicNeeded = PERIODIC_POLICIES.includes(categoryForm.policy)
  const categoryValid =
    categoryMode === 'existing'
      ? existingCategory !== ''
      : /^[A-Za-z0-9_]{2,40}$/.test(categoryForm.category) &&
        categoryForm.label.trim().length >= 2 &&
        (!periodicNeeded || Number(categoryForm.review_period_days) > 0)

  const positive = (value: string) => Number(value) > 0
  const productValid =
    productForm.code.trim().length >= 2 &&
    productForm.display_name.trim().length >= 2 &&
    positive(productForm.unit_cost_try) &&
    positive(productForm.holding_cost_rate) &&
    Number(productForm.order_cost_try) >= 0 &&
    Number(productForm.lead_time_days) >= 0

  const canSubmit = !pending && categoryValid && productValid

  const resetAll = () => {
    setCategoryForm(EMPTY_CATEGORY)
    setProductForm(EMPTY_PRODUCT)
    setCategoryMode('new')
  }

  const submitProduct = async (categoryCode: string, categoryLabel: string) => {
    const created = await createCatalogItem({
      code: productForm.code.trim(),
      display_name: productForm.display_name.trim(),
      category: categoryCode,
      subcategory: productForm.subcategory.trim() || null,
      item: null,
      unit_cost_try: Number(productForm.unit_cost_try),
      holding_cost_rate: Number(productForm.holding_cost_rate),
      order_cost_try: Number(productForm.order_cost_try),
      lead_time_days: Number(productForm.lead_time_days),
      lead_time_std_days: Number(productForm.lead_time_std_days) || 0,
      demand_model_type: null,
      shelf_life_days: Number(productForm.shelf_life_days) || null,
      criticality_class: productForm.criticality_class,
    })
    setNotice(`"${created.display_name}" ürünü "${categoryLabel}" kategorisine eklendi.`)
    resetAll()
    loadCategories()
    void reloadReference()
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!canSubmit) return

    setPending(true)
    setError(null)
    setNotice(null)
    try {
      if (categoryMode === 'existing') {
        if (!selectedExisting) {
          setError('Bir kategori seçmelisiniz.')
          return
        }
        await submitProduct(selectedExisting.category, selectedExisting.label)
        return
      }

      // Yeni kategori modu: önce kategori, başarılıysa ürün.
      const createdCategory = await createCategory({
        category: categoryForm.category.trim(),
        label: categoryForm.label.trim(),
        policy: categoryForm.policy,
        default_demand_model: categoryForm.default_demand_model,
        review_policy: periodicNeeded ? 'PERIODIC' : 'CONTINUOUS',
        review_period_days: periodicNeeded ? Number(categoryForm.review_period_days) : null,
      })

      try {
        await submitProduct(createdCategory.category, createdCategory.label)
      } catch (productError) {
        // Kategori zaten oluştu; ikinci kez oluşturmayı denemesin diye
        // formu "var olan kategori" moduna geçirip yeni kategoriyi seçili
        // bırakıyoruz — kullanıcı yalnızca ürün bilgilerini düzeltip
        // tekrar dener.
        setCategories((current) => [...current, createdCategory])
        setExistingCategory(createdCategory.category)
        setCategoryMode('existing')
        setError(
          `"${createdCategory.label}" kategorisi oluşturuldu, ancak ürün eklenemedi: ` +
            toErrorMessage(productError),
        )
      }
    } catch (caught) {
      setError(toErrorMessage(caught))
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
          Yeni Ürün Ekle
        </h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Kategoriyi ve ürünü aynı formda, sıfırdan girin — ikisi de doğrudan veritabanına
          kaydedilir.
        </p>
      </div>

      {notice && (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3"
        >
          <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-healthy-600" aria-hidden="true" />
          <p className="flex-1 text-sm text-healthy-800">{notice}</p>
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="cursor-pointer text-xs text-healthy-700 underline"
          >
            kapat
          </button>
        </div>
      )}
      {error && <ErrorBanner message={error} />}

      <form onSubmit={handleSubmit} className="space-y-5">
        {/* ---- Kategori ---- */}
        <Card
          title="1. Kategori"
          subtitle="Kategori bir etiket değil, bir matematik tercihidir: seçilen motor bu kategorideki tüm ürünlerin stok hesabını belirler."
          actions={
            <div className="inline-flex rounded-lg border border-slate-300 p-0.5">
              <button
                type="button"
                onClick={() => setCategoryMode('new')}
                className={`cursor-pointer rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                  categoryMode === 'new'
                    ? 'bg-brand-600 text-white'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                Yeni kategori
              </button>
              <button
                type="button"
                onClick={() => setCategoryMode('existing')}
                disabled={active.length === 0}
                className={`cursor-pointer rounded-md px-3 py-1.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
                  categoryMode === 'existing'
                    ? 'bg-brand-600 text-white'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                Var olan kategori
              </button>
            </div>
          }
        >
          {loadingCategories ? (
            <div className="flex items-center gap-2 py-4 text-sm text-slate-500">
              <Spinner /> Kategoriler yükleniyor…
            </div>
          ) : categoryMode === 'existing' ? (
            <div className="max-w-md">
              <label htmlFor="p-existing-cat" className="mb-1 block text-sm font-medium text-slate-700">
                Kategori <span className="text-critical-500">*</span>
              </label>
              <select
                id="p-existing-cat"
                value={existingCategory}
                onChange={(e) => setExistingCategory(e.target.value)}
                className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
              >
                {active.map((category) => (
                  <option key={category.category} value={category.category}>
                    {category.label}
                  </option>
                ))}
              </select>
              {selectedExisting && (
                <p className="mt-1.5">
                  <span
                    title={selectedExisting.policy_rationale}
                    className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      POLICY_BADGE[selectedExisting.policy] ?? ''
                    }`}
                  >
                    {selectedExisting.policy_label}
                  </span>
                </p>
              )}
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="p-cat-code" className="mb-1 block text-sm font-medium text-slate-700">
                  Kategori kodu <span className="text-critical-500">*</span>
                </label>
                <input
                  id="p-cat-code"
                  required
                  value={categoryForm.category}
                  onChange={(e) => setCategoryForm({ ...categoryForm, category: e.target.value })}
                  placeholder="Temizlik"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
                />
                <p className="mt-1 text-xs text-slate-500">
                  Harf, rakam ve alt çizgi. Ürün kayıtlarında saklanır, sonradan değişmez.
                </p>
              </div>

              <div>
                <label htmlFor="p-cat-label" className="mb-1 block text-sm font-medium text-slate-700">
                  Görünen ad <span className="text-critical-500">*</span>
                </label>
                <input
                  id="p-cat-label"
                  required
                  value={categoryForm.label}
                  onChange={(e) => setCategoryForm({ ...categoryForm, label: e.target.value })}
                  placeholder="Temizlik Malzemeleri"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div className="sm:col-span-2">
                <label htmlFor="p-cat-policy" className="mb-1 block text-sm font-medium text-slate-700">
                  Hesaplama motoru <span className="text-critical-500">*</span>
                </label>
                <select
                  id="p-cat-policy"
                  value={categoryForm.policy}
                  onChange={(e) =>
                    setCategoryForm({
                      ...categoryForm,
                      policy: e.target.value as InventoryPolicyCode,
                    })
                  }
                  className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  {POLICY_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-xs text-slate-500">
                  {POLICY_OPTIONS.find((p) => p.value === categoryForm.policy)?.hint}
                </p>
              </div>

              {periodicNeeded && (
                <div>
                  <label htmlFor="p-cat-period" className="mb-1 block text-sm font-medium text-slate-700">
                    Gözden geçirme aralığı (gün) <span className="text-critical-500">*</span>
                  </label>
                  <input
                    id="p-cat-period"
                    type="number"
                    min={1}
                    max={365}
                    required
                    value={categoryForm.review_period_days}
                    onChange={(e) =>
                      setCategoryForm({ ...categoryForm, review_period_days: e.target.value })
                    }
                    placeholder="30"
                    className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                  />
                </div>
              )}

              <div>
                <label htmlFor="p-cat-demand" className="mb-1 block text-sm font-medium text-slate-700">
                  Varsayılan talep modeli
                </label>
                <select
                  id="p-cat-demand"
                  value={categoryForm.default_demand_model}
                  onChange={(e) =>
                    setCategoryForm({
                      ...categoryForm,
                      default_demand_model: e.target.value as DemandModelCode,
                    })
                  }
                  className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  <option value="MOVING_AVERAGE">Hareketli ortalama</option>
                  <option value="WEIGHTED_MOVING_AVERAGE">Ağırlıklı hareketli ortalama</option>
                  <option value="WEIBULL">Weibull (arıza tabanlı)</option>
                </select>
              </div>
            </div>
          )}
        </Card>

        {/* ---- Ürün ---- */}
        <Card
          title="2. Ürün"
          subtitle="Aşağıdaki alanların hepsi doğrudan bir hesaba girer; boş bırakılan bir alan EOQ'nun sonucunu sessizce bozar."
        >
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label htmlFor="p-code" className="mb-1 block text-sm font-medium text-slate-700">
                Ürün kodu <span className="text-critical-500">*</span>
              </label>
              <input
                id="p-code"
                required
                value={productForm.code}
                onChange={(e) => setProductForm({ ...productForm, code: e.target.value })}
                placeholder="UPS_Batarya"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
              />
            </div>

            <div>
              <label htmlFor="p-name" className="mb-1 block text-sm font-medium text-slate-700">
                Ürün adı <span className="text-critical-500">*</span>
              </label>
              <input
                id="p-name"
                required
                value={productForm.display_name}
                onChange={(e) => setProductForm({ ...productForm, display_name: e.target.value })}
                placeholder="UPS Bataryası"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
            </div>

            <div>
              <label htmlFor="p-subcategory" className="mb-1 block text-sm font-medium text-slate-700">
                Alt kategori
              </label>
              <input
                id="p-subcategory"
                value={productForm.subcategory}
                onChange={(e) => setProductForm({ ...productForm, subcategory: e.target.value })}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
            </div>

            <div>
              <label htmlFor="p-unitcost" className="mb-1 block text-sm font-medium text-slate-700">
                Birim maliyet (TL) <span className="text-critical-500">*</span>
              </label>
              <input
                id="p-unitcost"
                type="number"
                min={0}
                step="any"
                required
                value={productForm.unit_cost_try}
                onChange={(e) => setProductForm({ ...productForm, unit_cost_try: e.target.value })}
                className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
              <p className="mt-1 text-xs text-slate-500">ABC sınıflandırmasına girer.</p>
            </div>

            <div>
              <label htmlFor="p-holding" className="mb-1 block text-sm font-medium text-slate-700">
                Elde tutma oranı <span className="text-critical-500">*</span>
              </label>
              <input
                id="p-holding"
                type="number"
                min={0}
                max={5}
                step="0.01"
                required
                value={productForm.holding_cost_rate}
                onChange={(e) =>
                  setProductForm({ ...productForm, holding_cost_rate: e.target.value })
                }
                className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
              <p className="mt-1 text-xs text-slate-500">Yıllık oran (0,20 = %20). EOQ'nun paydası.</p>
            </div>

            <div>
              <label htmlFor="p-ordercost" className="mb-1 block text-sm font-medium text-slate-700">
                Sipariş maliyeti (TL) <span className="text-critical-500">*</span>
              </label>
              <input
                id="p-ordercost"
                type="number"
                min={0}
                step="any"
                required
                value={productForm.order_cost_try}
                onChange={(e) => setProductForm({ ...productForm, order_cost_try: e.target.value })}
                className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
              <p className="mt-1 text-xs text-slate-500">Sipariş başına sabit maliyet.</p>
            </div>

            <div>
              <label htmlFor="p-lead" className="mb-1 block text-sm font-medium text-slate-700">
                Tedarik süresi (gün) <span className="text-critical-500">*</span>
              </label>
              <input
                id="p-lead"
                type="number"
                min={0}
                step="any"
                required
                value={productForm.lead_time_days}
                onChange={(e) => setProductForm({ ...productForm, lead_time_days: e.target.value })}
                className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
            </div>

            <div>
              <label htmlFor="p-leadstd" className="mb-1 block text-sm font-medium text-slate-700">
                Tedarik süresi sapması (gün)
              </label>
              <input
                id="p-leadstd"
                type="number"
                min={0}
                step="any"
                value={productForm.lead_time_std_days}
                onChange={(e) =>
                  setProductForm({ ...productForm, lead_time_std_days: e.target.value })
                }
                className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
              <p className="mt-1 text-xs text-slate-500">Boş bırakılırsa ortalamanın %25'i varsayılır.</p>
            </div>

            <div>
              <label htmlFor="p-shelf" className="mb-1 block text-sm font-medium text-slate-700">
                Raf ömrü (gün)
              </label>
              <input
                id="p-shelf"
                type="number"
                min={1}
                value={productForm.shelf_life_days}
                onChange={(e) => setProductForm({ ...productForm, shelf_life_days: e.target.value })}
                className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
              <p className="mt-1 text-xs text-slate-500">Yalnızca bozulabilir kalemlerde.</p>
            </div>

            <div>
              <label htmlFor="p-criticality" className="mb-1 block text-sm font-medium text-slate-700">
                Kritiklik (VED)
              </label>
              <select
                id="p-criticality"
                value={productForm.criticality_class}
                onChange={(e) =>
                  setProductForm({
                    ...productForm,
                    criticality_class: e.target.value as CriticalityClass,
                  })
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
                {CRITICALITY_OPTIONS.find((c) => c.value === productForm.criticality_class)?.hint}
              </p>
            </div>
          </div>
        </Card>

        <div className="flex gap-2">
          <button type="submit" disabled={!canSubmit} className="btn-primary">
            {pending ? (
              <Spinner />
            ) : categoryMode === 'new' ? (
              <Layers className="size-4" aria-hidden="true" />
            ) : (
              <PackagePlus className="size-4" aria-hidden="true" />
            )}
            {categoryMode === 'new' ? 'Kategoriyi ve ürünü ekle' : 'Ürünü ekle'}
          </button>
          <button type="button" onClick={resetAll} className="btn-secondary">
            Formu temizle
          </button>
        </div>
      </form>
    </div>
  )
}
