/**
 * Katalog ve Parametre Yönetimi (yönetici)
 * ==========================================
 *
 * İki sekme:
 *
 * * **Kategori Politikaları** — servis seviyesi, gözden geçirme rejimi ve
 *   Newsvendor maliyetleri. Bu ayarlar tüm kategoriyi etkilediği için,
 *   kaydetmeden önce hangi politika motorunun çalıştığı gösterilir.
 * * **Katalog** — kalem listesi, kritiklik (VED) ve maliyet düzenleme.
 *
 * Kalem silme yerine PASİFLEŞTİRME yapılır: geçmiş siparişler ve stok
 * hareketleri kaleme referans verir.
 */

import { useEffect, useState } from 'react'
import { Ban, PackagePlus, Save, Settings2, Table2 } from 'lucide-react'
import {
  createCatalogItem,
  deactivateCatalogItem,
  fetchCatalog,
  fetchCategories,
  fetchParameters,
  toErrorMessage,
  updateCatalogItem,
  updateParameters,
} from '../api/client'
import { CatalogItemForm } from '../components/CatalogItemForm'
import { Card, ErrorBanner, Spinner } from '../components/ui'
import { formatCurrency, formatPercent } from '../lib/format'
import { POLICY_BADGE, VED_BADGE } from '../lib/labels'
import type {
  CatalogItem,
  CatalogItemCreate,
  CategoryInfo,
  CategoryParameter,
  CriticalityClass,
} from '../types'

type Tab = 'policies' | 'catalog'

// ---------------------------------------------------------------------------
// Kategori politikaları
// ---------------------------------------------------------------------------

function ParameterRow({
  parameter,
  info,
  onSaved,
}: {
  parameter: CategoryParameter
  info: CategoryInfo | undefined
  onSaved: (updated: CategoryParameter) => void
}) {
  const [serviceLevel, setServiceLevel] = useState(parameter.service_level)
  const [reviewPolicy, setReviewPolicy] = useState(parameter.review_policy)
  const [reviewPeriod, setReviewPeriod] = useState<string>(
    parameter.review_period_days?.toString() ?? '',
  )
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const dirty =
    serviceLevel !== parameter.service_level ||
    reviewPolicy !== parameter.review_policy ||
    reviewPeriod !== (parameter.review_period_days?.toString() ?? '')

  const handleSave = async () => {
    setSaving(true)
    setError(null)
    setSaved(false)
    try {
      const updated = await updateParameters(parameter.category, {
        service_level: serviceLevel,
        review_policy: reviewPolicy,
        review_period_days: reviewPeriod ? Number(reviewPeriod) : null,
      })
      onSaved(updated)
      setSaved(true)
      window.setTimeout(() => setSaved(false), 2500)
    } catch (caught) {
      setError(toErrorMessage(caught))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{parameter.label}</h3>
          {info && (
            <span
              title={info.policy_rationale}
              className={`mt-1 inline-block cursor-help rounded px-2 py-0.5 text-[10px] font-medium ${
                POLICY_BADGE[info.policy] ?? 'bg-slate-100 text-slate-600'
              }`}
            >
              {info.policy_label} · {info.item_count} kalem
            </span>
          )}
        </div>

        <button
          type="button"
          onClick={() => void handleSave()}
          disabled={!dirty || saving}
          className="btn-primary py-1.5 text-xs"
        >
          {saving ? <Spinner className="size-3.5" /> : <Save className="size-3.5" />}
          {saved ? 'Kaydedildi' : 'Kaydet'}
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div>
          <div className="flex items-baseline justify-between">
            <label className="text-xs font-medium text-slate-700">Servis seviyesi</label>
            <span className="tabular text-xs font-semibold text-brand-700">
              {formatPercent(serviceLevel)}
            </span>
          </div>
          <input
            type="range"
            min={0.8}
            max={0.99}
            step={0.01}
            value={serviceLevel}
            onChange={(event) => setServiceLevel(Number(event.target.value))}
            className="mt-1 w-full cursor-pointer accent-brand-600"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">
            Gözden geçirme
          </label>
          <select
            value={reviewPolicy}
            onChange={(event) =>
              setReviewPolicy(event.target.value as CategoryParameter['review_policy'])
            }
            className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
          >
            <option value="CONTINUOUS">Sürekli (Q-sistemi)</option>
            <option value="PERIODIC">Periyodik (P-sistemi)</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-700">
            Aralık (gün)
            {reviewPolicy === 'PERIODIC' && <span className="text-critical-600"> *</span>}
          </label>
          <input
            type="number"
            min={1}
            max={365}
            value={reviewPeriod}
            disabled={reviewPolicy === 'CONTINUOUS'}
            onChange={(event) => setReviewPeriod(event.target.value)}
            className="tabular w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs text-slate-800 disabled:bg-slate-50 disabled:text-slate-400"
            placeholder={reviewPolicy === 'CONTINUOUS' ? 'Gerekmiyor' : 'Örn. 30'}
          />
        </div>
      </div>

      {(parameter.underage_cost_try || parameter.overage_cost_try) && (
        <p className="mt-3 text-xs text-slate-500">
          Newsvendor maliyetleri — stoksuz kalma:{' '}
          {formatCurrency(parameter.underage_cost_try ?? 0)} · elde kalma:{' '}
          {formatCurrency(parameter.overage_cost_try ?? 0)}
        </p>
      )}

      {error && (
        <div className="mt-3">
          <ErrorBanner message={error} />
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Katalog
// ---------------------------------------------------------------------------

function CatalogRow({
  item,
  onChanged,
}: {
  item: CatalogItem
  onChanged: (updated: CatalogItem | null) => void
}) {
  const [criticality, setCriticality] = useState<CriticalityClass>(item.criticality_class)
  const [unitCost, setUnitCost] = useState(String(item.unit_cost_try))
  const [leadTime, setLeadTime] = useState(String(item.lead_time_days))
  const [leadStd, setLeadStd] = useState(String(item.lead_time_std_days))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const dirty =
    criticality !== item.criticality_class ||
    Number(unitCost) !== item.unit_cost_try ||
    Number(leadTime) !== item.lead_time_days ||
    Number(leadStd) !== item.lead_time_std_days

  const handleSave = async () => {
    setBusy(true)
    setError(null)
    try {
      const updated = await updateCatalogItem(item.id, {
        criticality_class: criticality,
        unit_cost_try: Number(unitCost),
        lead_time_days: Number(leadTime),
        lead_time_std_days: Number(leadStd),
      })
      onChanged(updated)
    } catch (caught) {
      setError(toErrorMessage(caught))
    } finally {
      setBusy(false)
    }
  }

  const handleDeactivate = async () => {
    setBusy(true)
    setError(null)
    try {
      await deactivateCatalogItem(item.id)
      onChanged(null)
    } catch (caught) {
      setError(toErrorMessage(caught))
      setBusy(false)
    }
  }

  return (
    <tr className="hover:bg-slate-50">
      <td className="px-3 py-2">
        <p className="text-sm font-medium text-slate-900">{item.display_name}</p>
        <p className="text-xs text-slate-500">
          {item.category.replace(/_/g, ' ')}
          {item.shelf_life_days && ` · raf ömrü ${item.shelf_life_days} gün`}
        </p>
        {error && <p className="mt-1 text-xs text-critical-700">{error}</p>}
      </td>

      <td className="px-3 py-2">
        <select
          value={criticality}
          onChange={(event) => setCriticality(event.target.value as CriticalityClass)}
          className={`cursor-pointer rounded px-2 py-1 text-xs font-medium ${VED_BADGE[criticality]}`}
        >
          <option value="VITAL">Hayati</option>
          <option value="ESSENTIAL">Gerekli</option>
          <option value="DESIRABLE">Arzu edilir</option>
        </select>
      </td>

      <td className="px-3 py-2">
        <input
          type="number"
          min="0.01"
          step="0.01"
          value={unitCost}
          onChange={(event) => setUnitCost(event.target.value)}
          className="tabular w-28 rounded border border-slate-300 px-2 py-1 text-right text-xs"
        />
      </td>

      <td className="px-3 py-2">
        <div className="flex items-center gap-1">
          <input
            type="number"
            min="0"
            step="1"
            value={leadTime}
            onChange={(event) => setLeadTime(event.target.value)}
            className="tabular w-16 rounded border border-slate-300 px-2 py-1 text-right text-xs"
          />
          <span className="text-xs text-slate-400">±</span>
          <input
            type="number"
            min="0"
            step="1"
            value={leadStd}
            onChange={(event) => setLeadStd(event.target.value)}
            title="Tedarik süresi standart sapması"
            className="tabular w-14 rounded border border-slate-300 px-2 py-1 text-right text-xs"
          />
        </div>
      </td>

      <td className="px-3 py-2">
        <div className="flex items-center justify-end gap-1">
          <button
            type="button"
            onClick={() => void handleSave()}
            disabled={!dirty || busy}
            className="btn-secondary px-2 py-1 text-xs"
          >
            {busy ? <Spinner className="size-3" /> : <Save className="size-3" />}
            Kaydet
          </button>
          <button
            type="button"
            onClick={() => void handleDeactivate()}
            disabled={busy}
            title="Kalemi pasifleştir (silinmez, geçmiş kayıtlar korunur)"
            className="btn-ghost px-2 py-1 text-xs hover:text-critical-700"
          >
            <Ban className="size-3" />
          </button>
        </div>
      </td>
    </tr>
  )
}

// ---------------------------------------------------------------------------
// Sayfa
// ---------------------------------------------------------------------------

export function AdminCatalogPage() {
  const [tab, setTab] = useState<Tab>('policies')
  const [parameters, setParameters] = useState<CategoryParameter[]>([])
  const [categories, setCategories] = useState<CategoryInfo[]>([])
  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [itemFormOpen, setItemFormOpen] = useState(false)
  const [creating, setCreating] = useState(false)

  /** Yeni kalemi ekler ve listeyi tazeler. */
  const handleCreateItem = async (payload: CatalogItemCreate) => {
    setCreating(true)
    setError(null)
    try {
      const created = await createCatalogItem(payload)
      // Listeyi yeniden çekmek yerine yerinde ekliyoruz: sunucu zaten
      // oluşturulan kaydın tamamını döndürüyor.
      setCatalog((current) => [...current, created])
      setItemFormOpen(false)
      return true
    } catch (caught) {
      setError(toErrorMessage(caught))
      return false
    } finally {
      setCreating(false)
    }
  }

  useEffect(() => {
    Promise.all([fetchParameters(), fetchCategories(), fetchCatalog()])
      .then(([params, cats, items]) => {
        setParameters(params)
        setCategories(cats)
        setCatalog(items)
      })
      .catch((caught) => setError(toErrorMessage(caught)))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-3 py-24 text-slate-500">
        <Spinner className="size-5" />
        <span className="text-sm">Yönetim verileri yükleniyor…</span>
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
            Katalog & Parametre Yönetimi
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Değişiklikler denetim kaydına (audit log) yazılır.
          </p>
        </div>

        <div className="inline-flex rounded-lg border border-slate-300 p-0.5">
          <button
            type="button"
            onClick={() => setTab('policies')}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              tab === 'policies' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Settings2 className="size-3.5" />
            Kategori Politikaları
          </button>
          <button
            type="button"
            onClick={() => setTab('catalog')}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
              tab === 'catalog' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'
            }`}
          >
            <Table2 className="size-3.5" />
            Katalog ({catalog.length})
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}

      {tab === 'policies' ? (
        <div className="space-y-3">
          {parameters.map((parameter) => (
            <ParameterRow
              key={parameter.category}
              parameter={parameter}
              info={categories.find((c) => c.category === parameter.category)}
              onSaved={(updated) =>
                setParameters((current) =>
                  current.map((p) => (p.category === updated.category ? updated : p)),
                )
              }
            />
          ))}
        </div>
      ) : (
        <Card
          title="Envanter Kalemleri"
          subtitle="Kritiklik (VED), birim maliyet ve tedarik süresi dağılımı düzenlenebilir."
          actions={
            <button
              type="button"
              onClick={() => setItemFormOpen((open) => !open)}
              className="btn-primary py-1.5 text-xs"
            >
              <PackagePlus className="size-3.5" aria-hidden="true" />
              {itemFormOpen ? 'Vazgeç' : 'Ürün ekle'}
            </button>
          }
        >
          {itemFormOpen && (
            <div className="mb-5">
              <CatalogItemForm
                categories={categories}
                pending={creating}
                onCancel={() => setItemFormOpen(false)}
                onSubmit={handleCreateItem}
              />
            </div>
          )}

          <div className="thin-scroll -mx-5 max-h-[36rem] overflow-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead className="sticky top-0 bg-slate-50">
                <tr className="border-b border-slate-200">
                  <th className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                    Kalem
                  </th>
                  <th className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                    Kritiklik (VED)
                  </th>
                  <th className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                    Birim Maliyet (TL)
                  </th>
                  <th className="px-3 py-2.5 text-left text-xs font-medium text-slate-600">
                    Tedarik Süresi (gün ± std)
                  </th>
                  <th className="px-3 py-2.5 text-right text-xs font-medium text-slate-600">
                    İşlem
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {catalog.map((item) => (
                  <CatalogRow
                    key={item.id}
                    item={item}
                    onChanged={(updated) =>
                      setCatalog((current) =>
                        updated === null
                          ? current.filter((i) => i.id !== item.id)
                          : current.map((i) => (i.id === updated.id ? updated : i)),
                      )
                    }
                  />
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
