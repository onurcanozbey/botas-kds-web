/**
 * Giriş Ekranı
 * =============
 *
 * İki giriş seçeneği sunar: **Yönetici** ve **Kullanıcı**. Teknik olarak
 * ikisi de aynı uç noktaya gider — rol, sunucudaki hesap kaydından gelir,
 * seçilen sekmeden DEĞİL. Sekme yalnızca iki şeye yarar:
 *
 *   1. Kullanıcıya doğru yerde olduğunu hissettirir (kurumsal sistemlerde
 *      beklenen bir ayrım).
 *   2. Giriş sonrası varsayılan sayfayı belirler: yönetici panele,
 *      kullanıcı kendi taleplerine düşer.
 *
 * Sekmenin yetki üzerinde HİÇBİR etkisi yoktur; kullanıcı sekmesinden giren
 * bir yönetici yine yönetici yetkisiyle çalışır. Aksini kurmak, istemcinin
 * seçimine güvenmek olurdu.
 */

import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { GaugeCircle, HardHat, LogIn, ShieldCheck, UserPlus } from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { ErrorBanner, Spinner } from '../components/ui'

type LoginMode = 'admin' | 'user'

interface LocationState {
  from?: string
  registered?: string
}

const MODE_CONFIG: Record<
  LoginMode,
  { label: string; icon: typeof ShieldCheck; hint: string; landing: string }
> = {
  admin: {
    label: 'Yönetici Girişi',
    icon: ShieldCheck,
    hint: 'Talepleri karşılayan, sipariş yürüten ve stok yöneten hesaplar.',
    landing: '/genel-ozet',
  },
  user: {
    label: 'Kullanıcı Girişi',
    icon: HardHat,
    hint: 'Sahadan malzeme talebi açan ve taleplerini izleyen hesaplar.',
    landing: '/taleplerim',
  },
}

export function LoginPage() {
  const [mode, setMode] = useState<LoginMode>('user')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  const navigate = useNavigate()
  const location = useLocation()
  const state = location.state as LocationState | null

  const login = useAuthStore((s) => s.login)
  const loading = useAuthStore((s) => s.loading)
  const error = useAuthStore((s) => s.error)
  const clearError = useAuthStore((s) => s.clearError)
  const status = useAuthStore((s) => s.status)
  const user = useAuthStore((s) => s.user)

  /** Giriş sonrası gidilecek adres. */
  const destination = (isAdmin: boolean) =>
    state?.from ?? (isAdmin ? '/genel-ozet' : '/taleplerim')

  useEffect(() => {
    if (status === 'authenticated' && user) {
      navigate(destination(user.is_admin), { replace: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status, user])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    const success = await login(username.trim(), password)
    if (success) {
      // Yönlendirme, gerçek role göre yapılır — seçilen sekmeye göre değil.
      const profile = useAuthStore.getState().user
      navigate(destination(Boolean(profile?.is_admin)), { replace: true })
    }
  }

  const config = MODE_CONFIG[mode]
  const ModeIcon = config.icon

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex flex-col items-center gap-3 text-center">
          <div className="grid size-14 place-items-center rounded-xl bg-brand-700 text-white">
            <GaugeCircle className="size-8" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">
              IT Donanım Güvenilirliği ve Stok Optimizasyonu
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              BOTAŞ · Karar Destek Sistemi
            </p>
          </div>
        </div>

        {state?.registered && (
          <div className="mb-4 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3 text-sm text-healthy-800">
            {state.registered}
          </div>
        )}

        <div className="card overflow-hidden">
          {/* ---- Giriş türü sekmeleri ---- */}
          <div className="grid grid-cols-2 border-b border-slate-200">
            {(Object.keys(MODE_CONFIG) as LoginMode[]).map((key) => {
              const item = MODE_CONFIG[key]
              const Icon = item.icon
              const active = mode === key
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => {
                    setMode(key)
                    if (error) clearError()
                  }}
                  className={`flex cursor-pointer items-center justify-center gap-2 px-4 py-3 text-sm font-medium transition-colors ${
                    active
                      ? 'bg-white text-brand-700'
                      : 'bg-slate-50 text-slate-500 hover:bg-slate-100'
                  }`}
                >
                  <Icon className="size-4" aria-hidden="true" />
                  {key === 'admin' ? 'Yönetici' : 'Kullanıcı'}
                </button>
              )
            })}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4 p-6">
            <div className="flex items-start gap-2 rounded-lg bg-slate-50 px-3 py-2">
              <ModeIcon className="mt-0.5 size-4 shrink-0 text-slate-400" aria-hidden="true" />
              <p className="text-xs leading-relaxed text-slate-600">{config.hint}</p>
            </div>

            <div>
              <label htmlFor="username" className="mb-1 block text-sm font-medium text-slate-700">
                Kullanıcı adı
              </label>
              <input
                id="username"
                type="text"
                autoComplete="username"
                autoFocus
                required
                value={username}
                onChange={(e) => {
                  setUsername(e.target.value)
                  if (error) clearError()
                }}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
            </div>

            <div>
              <label htmlFor="password" className="mb-1 block text-sm font-medium text-slate-700">
                Şifre
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value)
                  if (error) clearError()
                }}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
              />
            </div>

            {error && <ErrorBanner message={error} />}

            <button type="submit" disabled={loading} className="btn-primary w-full">
              {loading ? <Spinner /> : <LogIn className="size-4" aria-hidden="true" />}
              {loading ? 'Giriş yapılıyor…' : config.label}
            </button>

            <div className="border-t border-slate-100 pt-4 text-center">
              <p className="text-xs text-slate-500">Hesabınız yok mu?</p>
              <Link
                to="/kayit"
                className="mt-1 inline-flex items-center gap-1.5 text-sm font-medium text-brand-600 hover:text-brand-700"
              >
                <UserPlus className="size-4" aria-hidden="true" />
                Yeni kayıt oluştur
              </Link>
            </div>
          </form>
        </div>

        {/* PoC kolaylığı: demo hesaplar. Gerçek dağıtımda kaldırılmalıdır. */}
        <details className="mt-4 rounded-lg border border-slate-200 bg-white/60 px-4 py-3 text-xs text-slate-600">
          <summary className="cursor-pointer font-medium text-slate-700">
            Demo hesapları (yalnızca kavram kanıtı)
          </summary>
          <table className="mt-2 w-full">
            <tbody className="[&_td]:py-0.5">
              <tr>
                <td className="pr-3 font-mono">admin</td>
                <td className="pr-3 font-mono text-slate-400">admin123</td>
                <td>Sistem yöneticisi</td>
              </tr>
              <tr>
                <td className="pr-3 font-mono">ceyhan.admin</td>
                <td className="pr-3 font-mono text-slate-400">admin123</td>
                <td>Ceyhan yerleşke yöneticisi</td>
              </tr>
              <tr>
                <td className="pr-3 font-mono">ceyhan.kullanici</td>
                <td className="pr-3 font-mono text-slate-400">kullanici123</td>
                <td>Ceyhan saha kullanıcısı</td>
              </tr>
              <tr>
                <td className="pr-3 font-mono">dortyol.kullanici</td>
                <td className="pr-3 font-mono text-slate-400">kullanici123</td>
                <td>Dörtyol saha kullanıcısı</td>
              </tr>
            </tbody>
          </table>
        </details>
      </div>
    </div>
  )
}
