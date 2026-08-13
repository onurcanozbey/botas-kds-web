/**
 * Kategori ve Bölge Yönetimi
 * ============================
 *
 * İki referans tablosu tek sayfada: envanter **kategorileri** ve BOTAŞ
 * **bölgeleri/birimleri**. İkisi de kalem ve kullanıcı kayıtlarının
 * dayandığı temel tanımlar olduğu için aynı yerde durmaları, yöneticinin
 * "sistemi kurma" işini tek ekranda bitirmesini sağlıyor.
 *
 * **Kategori bir etiket değil, bir matematik tercihidir.** Yeni kategori
 * eklerken hesaplama motoru seçimi zorunlu tutuluyor; seçilmeyen bir
 * kategori sunucuda sessizce Weibull+EOQ'ya düşer ve kullanıcı bunu fark
 * etmezdi.
 *
 * **Silme yok, pasifleştirme var.** Kaleme ve kullanıcıya referans veren
 * geçmiş kayıtlar (sipariş, talep, denetim izi) bu tanımlara bağlı; fiziksel
 * silme o geçmişi sahipsiz bırakırdı. Sunucu ayrıca bağlı kaydı olan bir
 * tanımın pasifleştirilmesini de reddediyor.
 */

import { Fragment, useCallback, useEffect, useState } from 'react'
import { Building2, Layers, Plus, Power, RefreshCw } from 'lucide-react'
import {
  createCategory,
  createSite,
  fetchCategories,
  fetchSites,
  toErrorMessage,
  updateParameters,
  updateSite,
} from '../api/client'
import { SiteSelectField } from '../components/SiteSelectField'
import { Card, EmptyState, ErrorBanner, Spinner } from '../components/ui'
import { POLICY_BADGE } from '../lib/labels'
import { useCatalogStore } from '../store/useCatalogStore'
import type {
  CategoryInfo,
  DemandModelCode,
  InventoryPolicyCode,
  Site,
  SiteType,
} from '../types'

/** Hesaplama motorları ve ne zaman seçilecekleri. */
const POLICY_OPTIONS: Array<{
  value: InventoryPolicyCode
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

/**
 * Birim türleri, ait oldukları kurum grubuna göre gruplanmış olarak
 * sunulur. Grup, türden TÜRETİLİR — kullanıcı ayrıca seçmez; iki alanın
 * birbiriyle çelişmesi mümkün olmasın diye.
 */
const SITE_TYPE_GROUPS: Array<{
  group: string
  options: Array<{ value: SiteType; label: string }>
}> = [
  {
    group: 'Genel Müdürlük ve Merkez Birimler',
    options: [
      { value: 'GENEL_MUDURLUK', label: 'Genel Müdürlük' },
      { value: 'DAIRE_BASKANLIGI', label: 'Daire Başkanlığı' },
    ],
  },
  {
    group: 'Bölge ve İşletme Müdürlükleri',
    options: [
      { value: 'BOLGE_MUDURLUGU', label: 'Bölge Müdürlüğü' },
      { value: 'ISLETME_MUDURLUGU', label: 'İşletme Müdürlüğü' },
      { value: 'TERMINAL', label: 'Terminal' },
    ],
  },
  {
    group: 'Bağlı Ortaklıklar, İştirakler ve Proje Birimleri',
    options: [
      { value: 'BAGLI_ORTAKLIK', label: 'Bağlı Ortaklık' },
      { value: 'ISTIRAK', label: 'İştirak' },
      { value: 'OFIS', label: 'Ofis' },
      { value: 'PROJE_BIRIMI', label: 'Proje Birimi' },
    ],
  },
]

interface CategoryForm {
  category: string
  label: string
  policy: InventoryPolicyCode
  default_demand_model: DemandModelCode
  review_period_days: string
}

const EMPTY_CATEGORY: CategoryForm = {
  category: '',
  label: '',
  policy: 'WEIBULL_EOQ',
  default_demand_model: 'MOVING_AVERAGE',
  review_period_days: '',
}

interface SiteForm {
  code: string
  name: string
  site_type: SiteType
  parent_id: number | null
  city: string
  district: string
}

const EMPTY_SITE: SiteForm = {
  code: '',
  name: '',
  site_type: 'ISLETME_MUDURLUGU',
  parent_id: null,
  city: '',
  district: '',
}

/** Bu motorlar sabit takvimde gözden geçirilir; aralık girilmesi gerekir. */
const PERIODIC_POLICIES: InventoryPolicyCode[] = ['EOQ_PERIODIC', 'NEWSVENDOR_FEFO', 'MRP_LITE']

export function AdminOrgPage() {
  const reloadReference = useCatalogStore((state) => state.loadReference)

  const [categories, setCategories] = useState<CategoryInfo[]>([])
  const [sites, setSites] = useState<Site[]>([])
  const [loading, setLoading] = useState(true)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [categoryForm, setCategoryForm] = useState<CategoryForm>(EMPTY_CATEGORY)
  const [categoryOpen, setCategoryOpen] = useState(false)
  const [siteForm, setSiteForm] = useState<SiteForm>(EMPTY_SITE)
  const [siteOpen, setSiteOpen] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      // Pasifler de isteniyor: yönetici kapattığı tanımı listede görmeye ve
      // yeniden açmaya devam edebilmeli.
      const [categoryList, siteList] = await Promise.all([
        fetchCategories(true),
        fetchSites(),
      ])
      setCategories(categoryList)
      setSites(siteList)
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const periodicNeeded = PERIODIC_POLICIES.includes(categoryForm.policy)
  const canSubmitCategory =
    !pending &&
    /^[A-Za-z0-9_]{2,40}$/.test(categoryForm.category) &&
    categoryForm.label.trim().length >= 2 &&
    (!periodicNeeded || Number(categoryForm.review_period_days) > 0)

  const canSubmitSite =
    !pending &&
    /^[A-Z0-9_]{2,20}$/.test(siteForm.code) &&
    siteForm.name.trim().length >= 3

  const handleCategorySubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!canSubmitCategory) return

    setPending(true)
    setError(null)
    try {
      await createCategory({
        category: categoryForm.category.trim(),
        label: categoryForm.label.trim(),
        policy: categoryForm.policy,
        default_demand_model: categoryForm.default_demand_model,
        review_policy: periodicNeeded ? 'PERIODIC' : 'CONTINUOUS',
        review_period_days: periodicNeeded
          ? Number(categoryForm.review_period_days)
          : null,
      })
      setNotice(`"${categoryForm.label}" kategorisi eklendi.`)
      setCategoryForm(EMPTY_CATEGORY)
      setCategoryOpen(false)
      await load()
      // Kabuktaki referans verisi de tazelensin; kategori seçicileri
      // yeni kaydı hemen göstermeli.
      void reloadReference()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  const handleSiteSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!canSubmitSite) return

    setPending(true)
    setError(null)
    try {
      await createSite({
        code: siteForm.code.trim().toUpperCase(),
        name: siteForm.name.trim(),
        site_type: siteForm.site_type,
        parent_id: siteForm.parent_id,
        city: siteForm.city.trim() || null,
        district: siteForm.district.trim() || null,
      })
      setNotice(`"${siteForm.name}" birimi eklendi.`)
      setSiteForm(EMPTY_SITE)
      setSiteOpen(false)
      await load()
      void reloadReference()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  const toggleCategory = async (category: CategoryInfo) => {
    setPending(true)
    setError(null)
    try {
      await updateParameters(category.category, { is_active: !category.is_active })
      setNotice(
        `"${category.label}" ${category.is_active ? 'pasifleştirildi' : 'yeniden etkinleştirildi'}.`,
      )
      await load()
      void reloadReference()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  const toggleSite = async (site: Site) => {
    setPending(true)
    setError(null)
    try {
      await updateSite(site.id, { is_active: !site.is_active })
      setNotice(
        `"${site.name}" ${site.is_active ? 'pasifleştirildi' : 'yeniden etkinleştirildi'}.`,
      )
      await load()
      void reloadReference()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="space-y-5">
      {notice && (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3 text-sm text-healthy-800"
        >
          {notice}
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

      {/* ================= Kategoriler ================= */}
      <Card
        title="Envanter Kategorileri"
        subtitle="Her kategori bir hesaplama motoruna bağlıdır; motor seçimi kalemin hangi matematikle yönetileceğini belirler."
        actions={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => void load()}
              disabled={loading}
              className="btn-secondary py-1.5 text-xs"
            >
              {loading ? <Spinner /> : <RefreshCw className="size-3.5" aria-hidden="true" />}
              Yenile
            </button>
            <button
              type="button"
              onClick={() => setCategoryOpen((open) => !open)}
              className="btn-primary py-1.5 text-xs"
            >
              <Plus className="size-3.5" aria-hidden="true" />
              {categoryOpen ? 'Vazgeç' : 'Kategori ekle'}
            </button>
          </div>
        }
      >
        {categoryOpen && (
          <form
            onSubmit={handleCategorySubmit}
            className="mb-5 space-y-4 rounded-lg bg-slate-50 p-4"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="c-code"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Kategori kodu <span className="text-critical-500">*</span>
                </label>
                <input
                  id="c-code"
                  required
                  value={categoryForm.category}
                  onChange={(e) =>
                    setCategoryForm({ ...categoryForm, category: e.target.value })
                  }
                  placeholder="Temizlik"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
                />
                <p className="mt-1 text-xs text-slate-500">
                  Harf, rakam ve alt çizgi. Kalem kayıtlarında saklanır, sonradan
                  değişmez.
                </p>
              </div>

              <div>
                <label
                  htmlFor="c-label"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Görünen ad <span className="text-critical-500">*</span>
                </label>
                <input
                  id="c-label"
                  required
                  value={categoryForm.label}
                  onChange={(e) =>
                    setCategoryForm({ ...categoryForm, label: e.target.value })
                  }
                  placeholder="Temizlik Malzemeleri"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div className="sm:col-span-2">
                <label
                  htmlFor="c-policy"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Hesaplama motoru <span className="text-critical-500">*</span>
                </label>
                <select
                  id="c-policy"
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
                  <label
                    htmlFor="c-period"
                    className="mb-1 block text-sm font-medium text-slate-700"
                  >
                    Gözden geçirme aralığı (gün){' '}
                    <span className="text-critical-500">*</span>
                  </label>
                  <input
                    id="c-period"
                    type="number"
                    min={1}
                    max={365}
                    required
                    value={categoryForm.review_period_days}
                    onChange={(e) =>
                      setCategoryForm({
                        ...categoryForm,
                        review_period_days: e.target.value,
                      })
                    }
                    placeholder="30"
                    className="tabular w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                  />
                  <p className="mt-1 text-xs text-slate-500">
                    Bu motor sabit takvimde çalışır; aralık verilmezse hesap
                    sessizce varsayılana düşerdi.
                  </p>
                </div>
              )}

              <div>
                <label
                  htmlFor="c-demand"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Varsayılan talep modeli
                </label>
                <select
                  id="c-demand"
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
                  <option value="WEIGHTED_MOVING_AVERAGE">
                    Ağırlıklı hareketli ortalama
                  </option>
                  <option value="WEIBULL">Weibull (arıza tabanlı)</option>
                </select>
              </div>
            </div>

            <button type="submit" disabled={!canSubmitCategory} className="btn-primary">
              {pending ? <Spinner /> : <Plus className="size-4" aria-hidden="true" />}
              Kategoriyi ekle
            </button>
          </form>
        )}

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
            <Spinner /> Yükleniyor…
          </div>
        ) : categories.length === 0 ? (
          <EmptyState icon={<Layers className="size-10" />} title="Kategori bulunmuyor" />
        ) : (
          <div className="thin-scroll overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                  <th className="px-3 py-2 font-medium">Kategori</th>
                  <th className="px-3 py-2 font-medium">Hesaplama motoru</th>
                  <th className="px-3 py-2 font-medium">Gözden geçirme</th>
                  <th className="px-3 py-2 text-right font-medium">Kalem</th>
                  <th className="px-3 py-2 font-medium">Durum</th>
                  <th className="px-3 py-2 font-medium">İşlem</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {categories.map((category) => (
                  <tr key={category.category} className="hover:bg-slate-50">
                    <td className="px-3 py-2">
                      <p className="font-medium text-slate-900">{category.label}</p>
                      <p className="font-mono text-xs text-slate-400">
                        {category.category}
                        {category.is_builtin && (
                          <span className="ml-1.5 font-sans text-slate-500">
                            · yerleşik
                          </span>
                        )}
                      </p>
                    </td>
                    <td className="px-3 py-2">
                      <span
                        title={category.policy_rationale}
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          POLICY_BADGE[category.policy] ?? ''
                        }`}
                      >
                        {category.policy_label}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-600">
                      {category.review_policy_label}
                    </td>
                    <td className="tabular px-3 py-2 text-right text-slate-900">
                      {category.item_count}
                    </td>
                    <td className="px-3 py-2">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          category.is_active
                            ? 'bg-healthy-50 text-healthy-700 ring-1 ring-healthy-200'
                            : 'bg-slate-100 text-slate-500 ring-1 ring-slate-200'
                        }`}
                      >
                        {category.is_active ? 'Etkin' : 'Pasif'}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <button
                        type="button"
                        disabled={pending || category.is_builtin}
                        onClick={() => void toggleCategory(category)}
                        title={
                          category.is_builtin
                            ? 'Yerleşik kategoriler pasifleştirilemez'
                            : category.is_active
                              ? 'Pasifleştir'
                              : 'Yeniden etkinleştir'
                        }
                        className="btn-secondary px-2 py-1 text-xs"
                      >
                        <Power className="size-3" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* ================= Bölgeler ================= */}
      <Card
        title="Bölgeler ve Birimler"
        subtitle="Kurum şeması üç bölümden oluşur: merkez birimler, saha müdürlükleri ve bağlı ortaklıklar. Bölüm, seçilen birim tipinden türetilir."
        actions={
          <button
            type="button"
            onClick={() => setSiteOpen((open) => !open)}
            className="btn-primary py-1.5 text-xs"
          >
            <Plus className="size-3.5" aria-hidden="true" />
            {siteOpen ? 'Vazgeç' : 'Birim ekle'}
          </button>
        }
      >
        {siteOpen && (
          <form
            onSubmit={handleSiteSubmit}
            className="mb-5 space-y-4 rounded-lg bg-slate-50 p-4"
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="s-code"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Birim kodu <span className="text-critical-500">*</span>
                </label>
                <input
                  id="s-code"
                  required
                  value={siteForm.code}
                  onChange={(e) =>
                    setSiteForm({ ...siteForm, code: e.target.value.toUpperCase() })
                  }
                  placeholder="DGI5"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
                />
                <p className="mt-1 text-xs text-slate-500">
                  Büyük harf, rakam ve alt çizgi.
                </p>
              </div>

              <div>
                <label
                  htmlFor="s-name"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Birim adı <span className="text-critical-500">*</span>
                </label>
                <input
                  id="s-name"
                  required
                  value={siteForm.name}
                  onChange={(e) => setSiteForm({ ...siteForm, name: e.target.value })}
                  placeholder="Doğal Gaz İletim V. Bölge Müdürlüğü"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div>
                <label
                  htmlFor="s-type"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Birim tipi <span className="text-critical-500">*</span>
                </label>
                <select
                  id="s-type"
                  value={siteForm.site_type}
                  onChange={(e) =>
                    setSiteForm({ ...siteForm, site_type: e.target.value as SiteType })
                  }
                  className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  {SITE_TYPE_GROUPS.map((group) => (
                    <optgroup key={group.group} label={group.group}>
                      {group.options.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                </select>
                <p className="mt-1 text-xs text-slate-500">
                  Tip, birimin hangi kategorileri stokladığını belirler.
                </p>
              </div>

              <div>
                <label
                  htmlFor="s-parent"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Bağlı olduğu üst birim
                </label>
                <SiteSelectField
                  id="s-parent"
                  sites={sites}
                  value={siteForm.parent_id}
                  onChange={(parentId) => setSiteForm({ ...siteForm, parent_id: parentId })}
                  allOptionLabel="Üst birim yok (kök)"
                />
              </div>

              <div>
                <label
                  htmlFor="s-city"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  İl
                </label>
                <input
                  id="s-city"
                  value={siteForm.city}
                  onChange={(e) => setSiteForm({ ...siteForm, city: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div>
                <label
                  htmlFor="s-district"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  İlçe
                </label>
                <input
                  id="s-district"
                  value={siteForm.district}
                  onChange={(e) => setSiteForm({ ...siteForm, district: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
            </div>

            <button type="submit" disabled={!canSubmitSite} className="btn-primary">
              {pending ? <Spinner /> : <Plus className="size-4" aria-hidden="true" />}
              Birimi ekle
            </button>
          </form>
        )}

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-10 text-sm text-slate-500">
            <Spinner /> Yükleniyor…
          </div>
        ) : sites.length === 0 ? (
          <EmptyState icon={<Building2 className="size-10" />} title="Birim bulunmuyor" />
        ) : (
          <div className="thin-scroll overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                  <th className="px-3 py-2 font-medium">Birim</th>
                  <th className="px-3 py-2 font-medium">Tip</th>
                  <th className="px-3 py-2 font-medium">Üst birim</th>
                  <th className="px-3 py-2 font-medium">Konum</th>
                  <th className="px-3 py-2 font-medium">İşlem</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {sites.map((site, index) => (
                  <Fragment key={site.id}>
                    {/* Grup başlığı: kurum şemasındaki üç bölüm. Sunucu
                        birimleri zaten grup sırasına göre döndürdüğü için
                        burada yalnızca değişim noktası yakalanıyor. */}
                    {site.org_group !== sites[index - 1]?.org_group && (
                      <tr className="bg-slate-50">
                        <td
                          colSpan={5}
                          className="px-3 py-1.5 text-[11px] font-semibold tracking-wider text-slate-500 uppercase"
                        >
                          {site.org_group_label}
                        </td>
                      </tr>
                    )}
                  <tr className="hover:bg-slate-50">
                    <td className="px-3 py-2">
                      {/* Girinti hiyerarşiyi görünür kılar; `depth` sunucudan
                          geliyor, istemcide yeniden hesaplanmıyor. */}
                      <p
                        className="font-medium text-slate-900"
                        style={{ paddingLeft: `${site.depth * 1.25}rem` }}
                      >
                        {site.depth > 0 && (
                          <span className="mr-1 text-slate-300">└</span>
                        )}
                        {site.name}
                      </p>
                      <p
                        className="font-mono text-xs text-slate-400"
                        style={{ paddingLeft: `${site.depth * 1.25}rem` }}
                      >
                        {site.code}
                      </p>
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-600">
                      {site.site_type_label}
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-600">
                      {site.parent_name ?? '—'}
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-600">
                      {site.location || '—'}
                    </td>
                    <td className="px-3 py-2">
                      <button
                        type="button"
                        disabled={pending}
                        onClick={() => void toggleSite(site)}
                        title="Pasifleştir"
                        className="btn-secondary px-2 py-1 text-xs"
                      >
                        <Power className="size-3" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
