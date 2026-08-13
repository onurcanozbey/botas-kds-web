/**
 * CSV Analiz Sayfası (v1 akışı)
 * ===============================
 *
 * Kalıcılık öncesi, dosya yükleme tabanlı tek kategorili analiz akışı.
 * Veritabanı destekli çok kategorili akış Envanter sayfasındadır.
 *
 * Bu akış BİLEREK korundu: kullanıcı, sisteme kayıtlı olmayan bir veri seti
 * üzerinde (ör. başka bir tesisin verisi, senaryo denemesi) hızlıca analiz
 * yapmak isteyebilir. Kalıcılığa yazmadan hesap yapmanın karşılığıdır.
 */

import { Dashboard } from '../components/Dashboard'
import { InfoBanner } from '../components/ui'

export function AnalysisPage() {
  return (
    <div className="space-y-5">
      <InfoBanner>
        Bu sayfa, sisteme kayıtlı olmayan bir veri seti üzerinde hızlı analiz yapmak
        içindir; sonuçlar veritabanına yazılmaz. Kayıtlı envanteri (yerleşke, sipariş,
        çoklu kategori) görmek için <strong>Envanter</strong> sayfasını kullanın.
      </InfoBanner>

      <Dashboard />
    </div>
  )
}
