/**
 * Üst Başlık Şeridi
 * ===================
 *
 * Uygulama kimliği ve backend bağlantı durumu göstergesi. Bağlantı rozeti,
 * "hesap neden çalışmıyor?" sorusunun en sık cevabını (API ayakta değil)
 * kullanıcıya sormadan gösterir.
 */

import { useEffect, useState } from 'react'
import { Activity, GaugeCircle } from 'lucide-react'
import { fetchHealth } from '../api/client'

type ConnectionState = 'checking' | 'online' | 'offline'

const STATE_STYLES: Record<ConnectionState, { dot: string; text: string; label: string }> = {
  checking: { dot: 'bg-slate-400', text: 'text-slate-500', label: 'Bağlantı denetleniyor…' },
  online: { dot: 'bg-healthy-500', text: 'text-healthy-700', label: 'Hesaplama motoru bağlı' },
  offline: { dot: 'bg-critical-500', text: 'text-critical-700', label: 'Hesaplama motoru kapalı' },
}

function ConnectionBadge() {
  const [state, setState] = useState<ConnectionState>('checking')
  const [version, setVersion] = useState<string>('')

  useEffect(() => {
    let cancelled = false

    fetchHealth()
      .then((health) => {
        if (cancelled) return
        setState('online')
        setVersion(health.version)
      })
      .catch(() => {
        if (!cancelled) setState('offline')
      })

    return () => {
      cancelled = true
    }
  }, [])

  const styles = STATE_STYLES[state]

  return (
    <div
      className="flex items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 ring-1 ring-white/15"
      title={
        state === 'offline'
          ? 'backend klasöründe `uvicorn app.main:app --reload` komutunu çalıştırın'
          : undefined
      }
    >
      <span className={`size-2 rounded-full ${styles.dot}`} aria-hidden="true" />
      <span className="text-xs font-medium text-white/90">
        {styles.label}
        {version && ` · v${version}`}
      </span>
    </div>
  )
}

export function Header() {
  return (
    <header className="bg-brand-800 text-white">
      <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-4 px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-white/10 ring-1 ring-white/15">
            <GaugeCircle className="size-6" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <h1 className="text-base leading-tight font-semibold sm:text-lg">
              IT Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu
            </h1>
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-brand-100">
              <Activity className="size-3" aria-hidden="true" />
              Weibull güvenilirlik modeli + EOQ / Güvenlik Stoku karar destek sistemi
            </p>
          </div>
        </div>

        <ConnectionBadge />
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto max-w-[1600px] px-6 py-5">
        <p className="text-xs leading-relaxed text-slate-500">
          <span className="font-medium text-slate-600">PoC Notu:</span> Bu uygulamadaki tüm
          arıza ve envanter verileri sentetiktir; gerçek BOTAŞ ekipman verisini temsil etmez
          (KVKK ve bilgi güvenliği politikaları gereği). Sistem gerçek veriyle kullanılmadan
          önce, bakım/CMMS kayıtlarından elde edilecek arıza geçmişiyle Weibull uyumunun
          yeniden doğrulanması gerekir.
        </p>
        <p className="mt-2 text-xs text-slate-400">
          Marmara Üniversitesi Endüstri Mühendisliği · BOTAŞ IT Stajı · Kavram Kanıtı
        </p>
      </div>
    </footer>
  )
}
