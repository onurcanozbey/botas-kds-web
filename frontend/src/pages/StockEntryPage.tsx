/**
 * Stok Girişi Sayfası (yönetici)
 * ================================
 *
 * Giriş formu + mevcut stok seviyeleri tablosu. Tablo, kullanıcının "şu an
 * ne kadar var?" sorusunu form doldururken yanıtlamasını sağlar.
 */

import { useEffect, useState } from 'react'
import { Search } from 'lucide-react'
import { fetchInventory, toErrorMessage } from '../api/client'
import { useCatalogStore } from '../store/useCatalogStore'
import { StockEntryForm } from '../components/StockEntryForm'
import { Card, ErrorBanner, Spinner } from '../components/ui'
import { formatCurrency, formatDecimal } from '../lib/format'
import type { InventoryRow } from '../types'

export function StockEntryPage() {
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)

  const [rows, setRows] = useState<InventoryRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [query, setQuery] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true)

    fetchInventory(selectedSiteId)
      .then((data) => {
        if (!cancelled) {
          setRows(data)
          setError(null)
        }
      })
      .catch((caught) => {
        if (!cancelled) setError(toErrorMessage(caught))
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [selectedSiteId])

  const filtered = query.trim()
    ? rows.filter((row) =>
        `${row.display_name} ${row.code} ${row.site_name}`
          .toLocaleLowerCase('tr')
          .includes(query.toLocaleLowerCase('tr')),
      )
    : rows

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-sm font-semibold tracking-wide text-slate-900 uppercase">
          Stok Girişi
        </h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Depoya gelen malzemeyi kaydedin; ilgili sipariş varsa otomatik kapanır ve
          denetim kaydı oluşur.
        </p>
      </div>

      <StockEntryForm />

      <Card
        title="Mevcut Stok Seviyeleri"
        subtitle="Giriş yapmadan önce eldeki miktarı buradan kontrol edebilirsiniz."
        actions={
          <label className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Kalem ara…"
              className="w-48 rounded-lg border border-slate-300 py-1.5 pr-3 pl-8 text-xs text-slate-700"
            />
          </label>
        }
        className="overflow-hidden"
      >
        {error && <ErrorBanner message={error} />}

        {loading ? (
          <div className="flex items-center justify-center gap-3 py-10 text-slate-500">
            <Spinner className="size-4" />
            <span className="text-sm">Stok listesi yükleniyor…</span>
          </div>
        ) : (
          <div className="thin-scroll -mx-5 -my-5 max-h-[28rem] overflow-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="sticky top-0 bg-slate-50">
                <tr className="border-b border-slate-200">
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Kalem
                  </th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-slate-600">
                    Yerleşke
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Mevcut
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Birim Maliyet
                  </th>
                  <th className="px-4 py-2.5 text-right text-xs font-medium text-slate-600">
                    Stok Değeri
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filtered.map((row) => (
                  <tr key={`${row.site_id}-${row.catalog_id}`} className="hover:bg-slate-50">
                    <td className="px-4 py-2">
                      <p className="font-medium text-slate-900">{row.display_name}</p>
                      <p className="text-xs text-slate-500">
                        {row.category.replace(/_/g, ' ')}
                      </p>
                    </td>
                    <td className="px-4 py-2 text-xs text-slate-600">{row.site_name}</td>
                    <td className="tabular px-4 py-2 text-right font-medium text-slate-900">
                      {formatDecimal(row.quantity_on_hand)}
                    </td>
                    <td className="tabular px-4 py-2 text-right text-slate-600">
                      {formatCurrency(row.unit_cost_try)}
                    </td>
                    <td className="tabular px-4 py-2 text-right text-slate-700">
                      {formatCurrency(row.stock_value_try)}
                    </td>
                  </tr>
                ))}
                {filtered.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-sm text-slate-500">
                      Aramayla eşleşen kalem bulunamadı.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
