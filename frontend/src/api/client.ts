/**
 * HTTP İstemcisi (axios)
 * ========================
 *
 * Backend ile tüm iletişim buradan geçer. Amaç, bileşenlerin doğrudan axios
 * bilmemesi: her uç nokta için tipli bir fonksiyon açığa çıkarılır ve hatalar
 * kullanıcıya gösterilebilir Türkçe mesajlara normalize edilir.
 *
 * Adres çözümü:
 *   - Geliştirmede VITE_API_BASE_URL boş bırakılır; istekler göreli '/api'
 *     yoluna gider ve Vite proxy'si bunu FastAPI'ye iletir (CORS yok).
 *   - Ayrı bir sunucuya bağlanmak için .env.local içinde VITE_API_BASE_URL
 *     tanımlanır.
 */

import axios, { AxiosError } from 'axios'
import type {
  AnalysisParameters,
  AnalyzeResponse,
  DatasetKind,
  FailureRecord,
  FleetRecord,
  HardwareProfile,
  SampleDataResponse,
  UploadResponse,
} from '../types'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? ''

export const http = axios.create({
  baseURL: `${BASE_URL}/api`,
  timeout: 60_000,
  headers: { 'Content-Type': 'application/json' },
})

/** FastAPI'nin döndürdüğü hata gövdelerini tek bir okunabilir mesaja indirger. */
export function toErrorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) {
    return error instanceof Error ? error.message : 'Bilinmeyen bir hata oluştu.'
  }

  const axiosError = error as AxiosError<{ detail?: unknown }>

  if (axiosError.code === 'ECONNABORTED') {
    return 'İstek zaman aşımına uğradı. Veri seti çok büyük olabilir.'
  }
  if (!axiosError.response) {
    return (
      'Backend sunucusuna ulaşılamıyor. ' +
      'backend klasöründe `uvicorn app.main:app --reload` komutunun çalıştığından emin olun.'
    )
  }

  const detail = axiosError.response.data?.detail

  if (typeof detail === 'string') return detail

  // Pydantic doğrulama hataları bir dizi olarak gelir.
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        const entry = item as { loc?: unknown[]; msg?: string }
        const field = Array.isArray(entry.loc) ? entry.loc.slice(1).join('.') : ''
        return field ? `${field}: ${entry.msg ?? ''}` : (entry.msg ?? '')
      })
      .filter(Boolean)
    if (messages.length > 0) return messages.join(' · ')
  }

  return `Sunucu hatası (${axiosError.response.status}).`
}

// ---------------------------------------------------------------------------
// Uç noktalar
// ---------------------------------------------------------------------------

export async function fetchHealth(): Promise<{ status: string; version: string }> {
  const { data } = await http.get('/health')
  return data
}

export async function fetchHardwareProfiles(): Promise<HardwareProfile[]> {
  const { data } = await http.get<HardwareProfile[]>('/hardware-profiles')
  return data
}

/** Demo amaçlı sentetik arıza geçmişi + filo envanteri üretir. */
export async function fetchSampleData(
  nSamplesPerType: number,
  seed: number,
): Promise<SampleDataResponse> {
  const { data } = await http.post<SampleDataResponse>('/sample-data', {
    n_samples_per_type: nSamplesPerType,
    seed,
  })
  return data
}

/** Tek bir CSV/XLSX dosyasını yükler; backend doğrulayıp kayıtları geri verir. */
export async function uploadDataset(
  dataset: DatasetKind,
  file: File,
): Promise<UploadResponse> {
  const form = new FormData()
  form.append('file', file)

  // Gövde FormData olduğunda axios, örnek üzerindeki application/json
  // başlığını otomatik kaldırır ve Content-Type'ı (multipart sınır değeriyle
  // birlikte) tarayıcıya bıraktığı için burada başlık belirtmiyoruz.
  const { data } = await http.post<UploadResponse>(`/upload/${dataset}`, form)
  return data
}

/** Weibull + EOQ zincirini çalıştırır ve tüm dashboard verisini döndürür. */
export async function analyze(payload: {
  failure_history: FailureRecord[]
  fleet_inventory: FleetRecord[]
  parameters: AnalysisParameters
}): Promise<AnalyzeResponse> {
  const { data } = await http.post<AnalyzeResponse>('/analyze', payload)
  return data
}

/**
 * Sonuç tablosunu CSV olarak indirir.
 *
 * Analiz sunucuda yeniden çalıştırılır (aynı girdi -> aynı çıktı, deterministik),
 * böylece indirilen dosya ekrandaki tabloyla birebir aynı olur.
 */
export async function downloadCsv(
  payload: {
    failure_history: FailureRecord[]
    fleet_inventory: FleetRecord[]
    parameters: AnalysisParameters
  },
  dataset: 'results' | 'cohort_detail' = 'results',
): Promise<void> {
  const response = await http.post('/analyze/export.csv', payload, {
    params: { dataset },
    responseType: 'blob',
  })

  const filename =
    dataset === 'results' ? 'kds_sonuclari.csv' : 'kds_kohort_detay.csv'

  const url = URL.createObjectURL(response.data as Blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}
