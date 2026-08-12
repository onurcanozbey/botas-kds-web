/**
 * Veri Yükleme Bileşeni (Data Uploader)
 * =======================================
 *
 * İki veri girdisi yolu sunar:
 *   1) Sentetik demo verisi üretme (kullanıcı sistemi hemen deneyebilsin).
 *   2) Kendi CSV/XLSX dosyalarını sürükle-bırak veya seçerek yükleme.
 *
 * Dosya doğrulaması BACKEND'de yapılır (tek doğruluk kaynağı); bu bileşen
 * yalnızca dosyayı gönderir ve dönen hata mesajını kullanıcıya gösterir.
 */

import { useRef, useState } from 'react'
import {
  CheckCircle2,
  Database,
  FileSpreadsheet,
  RotateCcw,
  Sparkles,
  UploadCloud,
  X,
} from 'lucide-react'
import { useKdsStore } from '../store/useKdsStore'
import type { DatasetKind, DatasetMeta } from '../types'
import { Card, ErrorBanner, Spinner } from './ui'
import { formatInteger } from '../lib/format'

const ACCEPTED_EXTENSIONS = '.csv,.xlsx,.xls'

const DATASET_LABELS: Record<DatasetKind, { title: string; columns: string }> = {
  failure_history: {
    title: 'Arıza Geçmişi',
    columns: 'hardware_type, time_to_failure_months',
  },
  fleet_inventory: {
    title: 'Filo Envanteri',
    columns:
      'hardware_type, device_age_months, quantity, unit_cost_try, holding_cost_rate, order_cost_try, lead_time_days, current_spare_stock',
  },
}

// ---------------------------------------------------------------------------
// Tek bir veri seti için bırakma alanı
// ---------------------------------------------------------------------------

function DropZone({ dataset }: { dataset: DatasetKind }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [isDragOver, setIsDragOver] = useState(false)

  const meta = useKdsStore((state) =>
    dataset === 'failure_history' ? state.failureMeta : state.fleetMeta,
  )
  const isUploading = useKdsStore((state) => state.uploading[dataset])
  const uploadError = useKdsStore((state) => state.uploadErrors[dataset])
  const uploadFile = useKdsStore((state) => state.uploadFile)
  const clearDataset = useKdsStore((state) => state.clearDataset)

  const labels = DATASET_LABELS[dataset]

  const handleFiles = (files: FileList | null) => {
    const file = files?.[0]
    if (file) void uploadFile(dataset, file)
  }

  return (
    <div>
      <div
        onDragOver={(event) => {
          event.preventDefault()
          setIsDragOver(true)
        }}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={(event) => {
          event.preventDefault()
          setIsDragOver(false)
          handleFiles(event.dataTransfer.files)
        }}
        className={`relative rounded-lg border-2 border-dashed p-5 transition-colors ${
          isDragOver
            ? 'border-brand-500 bg-brand-50'
            : meta
              ? 'border-healthy-200 bg-healthy-50/40'
              : 'border-slate-300 bg-slate-50'
        }`}
      >
        {meta ? (
          // ---- Yüklenmiş durum -------------------------------------------
          <div className="flex items-start gap-3">
            <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-healthy-600" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-slate-800" title={meta.filename}>
                {meta.filename}
              </p>
              <p className="mt-0.5 text-xs text-slate-600">
                {formatInteger(meta.rowCount)} satır · {meta.columns.length} sütun ·{' '}
                {meta.source === 'demo' ? 'sentetik demo verisi' : 'yüklenen dosya'}
              </p>
            </div>
            <button
              type="button"
              onClick={() => clearDataset(dataset)}
              title="Bu veri setini kaldır"
              aria-label={`${labels.title} verisini kaldır`}
              className="btn-ghost shrink-0 rounded-md p-1.5"
            >
              <X className="size-4" aria-hidden="true" />
            </button>
          </div>
        ) : (
          // ---- Boş durum --------------------------------------------------
          <div className="flex flex-col items-center gap-2 text-center">
            {isUploading ? (
              <Spinner className="size-6 text-brand-600" />
            ) : (
              <UploadCloud className="size-6 text-slate-400" aria-hidden="true" />
            )}
            <p className="text-sm text-slate-600">
              {isUploading ? (
                'Dosya doğrulanıyor…'
              ) : (
                <>
                  Dosyayı buraya sürükleyin veya{' '}
                  <button
                    type="button"
                    onClick={() => inputRef.current?.click()}
                    className="cursor-pointer font-medium text-brand-600 underline underline-offset-2 hover:text-brand-700"
                  >
                    bilgisayardan seçin
                  </button>
                </>
              )}
            </p>
            <p className="text-xs text-slate-500">CSV veya XLSX · en fazla 10 MB</p>
          </div>
        )}

        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_EXTENSIONS}
          onChange={(event) => {
            handleFiles(event.target.files)
            // Aynı dosyanın tekrar seçilebilmesi için girdiyi sıfırla.
            event.target.value = ''
          }}
          className="hidden"
        />
      </div>

      {uploadError && (
        <p className="mt-2 text-xs text-critical-700" role="alert">
          {uploadError}
        </p>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Veri önizleme tablosu
// ---------------------------------------------------------------------------

function PreviewTable({ meta }: { meta: DatasetMeta }) {
  return (
    <div className="thin-scroll overflow-x-auto rounded-lg border border-slate-200">
      <table className="w-full text-left text-xs">
        <thead className="bg-slate-50">
          <tr>
            {meta.columns.map((column) => (
              <th
                key={column}
                className="px-3 py-2 font-medium whitespace-nowrap text-slate-600"
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {meta.preview.map((row, index) => (
            <tr key={index} className="hover:bg-slate-50">
              {meta.columns.map((column) => (
                <td key={column} className="tabular px-3 py-1.5 whitespace-nowrap text-slate-700">
                  {String(row[column] ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Ana bileşen
// ---------------------------------------------------------------------------

export function DataUploader() {
  const [sampleSize, setSampleSize] = useState(250)
  const [seed, setSeed] = useState(42)
  const [showPreview, setShowPreview] = useState(false)

  const loadSampleData = useKdsStore((state) => state.loadSampleData)
  const loadingSample = useKdsStore((state) => state.loadingSample)
  const resetAll = useKdsStore((state) => state.resetAll)
  const error = useKdsStore((state) => state.error)
  const failureMeta = useKdsStore((state) => state.failureMeta)
  const fleetMeta = useKdsStore((state) => state.fleetMeta)

  const hasAnyData = Boolean(failureMeta || fleetMeta)

  return (
    <Card
      title="1 · Veri Girdisi"
      subtitle="Sentetik demo verisiyle deneyin ya da kendi arıza ve envanter dosyalarınızı yükleyin."
      actions={
        hasAnyData && (
          <button type="button" onClick={resetAll} className="btn-ghost py-1 text-xs">
            <RotateCcw className="size-3.5" aria-hidden="true" />
            Sıfırla
          </button>
        )
      }
    >
      <div className="space-y-5">
        {/* ---- Demo verisi ---------------------------------------------- */}
        <div className="rounded-lg border border-brand-200 bg-brand-50/60 p-4">
          <div className="flex flex-wrap items-end gap-4">
            <div className="flex items-center gap-2 text-sm font-medium text-brand-900">
              <Sparkles className="size-4" aria-hidden="true" />
              Sentetik demo verisi üret
            </div>

            <label className="text-xs text-slate-600">
              <span className="mb-1 block">Tür başına arıza kaydı</span>
              <input
                type="number"
                min={30}
                max={2000}
                step={10}
                value={sampleSize}
                onChange={(event) => setSampleSize(Number(event.target.value))}
                className="tabular w-28 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-800"
              />
            </label>

            <label className="text-xs text-slate-600">
              <span className="mb-1 block">Tohum (seed)</span>
              <input
                type="number"
                min={0}
                max={1000000}
                value={seed}
                onChange={(event) => setSeed(Number(event.target.value))}
                className="tabular w-24 rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm text-slate-800"
              />
            </label>

            <button
              type="button"
              onClick={() => void loadSampleData(sampleSize, seed)}
              disabled={loadingSample}
              className="btn-primary"
            >
              {loadingSample ? <Spinner /> : <Database className="size-4" aria-hidden="true" />}
              {loadingSample ? 'Üretiliyor…' : 'Üret ve Hesapla'}
            </button>
          </div>
          <p className="mt-2 text-xs text-brand-800/80">
            Tohum değeri aynı tutulduğunda aynı veri seti yeniden üretilir; sonuçlar
            tekrarlanabilir olur.
          </p>
        </div>

        {/* ---- Dosya yükleme -------------------------------------------- */}
        <div className="grid gap-4 md:grid-cols-2">
          {(['failure_history', 'fleet_inventory'] as const).map((dataset) => (
            <div key={dataset}>
              <div className="mb-2 flex items-center gap-2">
                <FileSpreadsheet className="size-4 text-slate-400" aria-hidden="true" />
                <h3 className="text-sm font-medium text-slate-800">
                  {DATASET_LABELS[dataset].title}
                </h3>
              </div>
              <DropZone dataset={dataset} />
              <p className="mt-2 text-xs leading-relaxed break-words text-slate-500">
                <span className="font-medium">Beklenen sütunlar:</span>{' '}
                <code className="text-[11px]">{DATASET_LABELS[dataset].columns}</code>
              </p>
            </div>
          ))}
        </div>

        {error && <ErrorBanner message={error} />}

        {/* ---- Önizleme --------------------------------------------------- */}
        {hasAnyData && (
          <div>
            <button
              type="button"
              onClick={() => setShowPreview((open) => !open)}
              className="btn-ghost px-0 text-xs font-medium text-brand-700 hover:bg-transparent hover:underline"
            >
              {showPreview ? 'Veri önizlemesini gizle' : 'Veri önizlemesini göster'}
            </button>

            {showPreview && (
              <div className="mt-3 grid gap-4 xl:grid-cols-2">
                {failureMeta && (
                  <div>
                    <p className="mb-1.5 text-xs font-medium text-slate-600">
                      Arıza Geçmişi — ilk 10 satır
                    </p>
                    <PreviewTable meta={failureMeta} />
                  </div>
                )}
                {fleetMeta && (
                  <div>
                    <p className="mb-1.5 text-xs font-medium text-slate-600">
                      Filo Envanteri — ilk 10 satır
                    </p>
                    <PreviewTable meta={fleetMeta} />
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </Card>
  )
}
