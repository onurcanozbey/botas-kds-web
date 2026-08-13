/**
 * Giriş Ekranı
 * =============
 *
 * Tek bir form. Önceki sürümde "Yönetici / Kullanıcı" sekmeleri vardı; rol
 * zaten sunucudaki hesap kaydından geldiği için sekme yalnızca giriş sonrası
 * açılacak sayfayı seçiyordu. Hesaplar artık yönetici tarafından açıldığından
 * kullanıcının hangi türde olduğunu seçmesine hiç gerek yok — yönlendirme
 * profildeki role bakılarak yapılıyor.
 *
 * Kayıt bağlantısı da kaldırıldı: sisteme kendi kaydını oluşturarak girmek
 * mümkün değil, hesabı yönetici açar ve şifreyi kullanıcıya iletir.
 */

import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { LogIn, ShieldCheck } from 'lucide-react'
import { BotasLogo } from '../components/BotasLogo'
import { ErrorBanner, Spinner } from '../components/ui'
import { ADMIN_HOME, USER_HOME } from '../components/RouteGuard'
import { useAuthStore } from '../store/useAuthStore'

interface LocationState {
  from?: string
}

export function LoginPage() {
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

  /** Giriş sonrası gidilecek adres — rolden türetilir, seçimden değil. */
  const destination = (role: string | undefined) =>
    state?.from ?? (role === 'USER' ? USER_HOME : ADMIN_HOME)

  useEffect(() => {
    if (status === 'authenticated' && user) {
      navigate(destination(user.role), { replace: true })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [status, user])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    const success = await login(username.trim(), password)
    if (success) {
      const profile = useAuthStore.getState().user
      navigate(destination(profile?.role), { replace: true })
    }
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden bg-brand-700 px-4 py-10">
      {/* Zemin dokusu: iki geniş, yumuşak kırmızı ışık. Düz bir kırmızı
          zemin bu boyutta bunaltıcı görünüyordu. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 opacity-70"
        style={{
          backgroundImage:
            'radial-gradient(60rem 40rem at 15% -10%, rgba(255,255,255,0.18), transparent 60%),' +
            'radial-gradient(50rem 35rem at 110% 110%, rgba(0,0,0,0.35), transparent 55%)',
        }}
      />

      <div className="relative w-full max-w-md">
        {/* ---- Kurum kimliği ---- */}
        <div className="mb-6 flex flex-col items-center gap-3 text-center">
          <div className="grid size-20 place-items-center rounded-2xl bg-white shadow-lg">
            <BotasLogo className="size-14 text-brand-600" title="BOTAŞ" />
          </div>
          <div>
            <p className="text-xs font-semibold tracking-[0.2em] text-brand-100 uppercase">
              BOTAŞ
            </p>
            <h1 className="mt-1 text-lg leading-snug font-semibold text-white">
              Donanım Güvenilirliği ve
              <br />
              Dinamik Stok Optimizasyonu
            </h1>
            <p className="mt-1.5 text-sm text-brand-100">Karar Destek Sistemi</p>
          </div>
        </div>

        {/* ---- Giriş kartı ---- */}
        <div className="rounded-xl bg-white p-6 shadow-2xl">
          <div className="mb-5 flex items-center gap-2 border-b border-slate-100 pb-4">
            <ShieldCheck className="size-4 shrink-0 text-brand-600" aria-hidden="true" />
            <p className="text-sm font-medium text-slate-700">Sisteme giriş</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="username"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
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
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:ring-1 focus:ring-brand-500 focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="password"
                className="mb-1 block text-sm font-medium text-slate-700"
              >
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
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-brand-500 focus:ring-1 focus:ring-brand-500 focus:outline-none"
              />
            </div>

            {error && <ErrorBanner message={error} />}

            <button type="submit" disabled={loading} className="btn-primary w-full">
              {loading ? <Spinner /> : <LogIn className="size-4" aria-hidden="true" />}
              {loading ? 'Giriş yapılıyor…' : 'Giriş yap'}
            </button>
          </form>

          <p className="mt-5 border-t border-slate-100 pt-4 text-center text-xs leading-relaxed text-slate-500">
            Hesaplar sistem yöneticisi tarafından açılır. Erişim için birim
            yöneticinizle iletişime geçin.
          </p>
        </div>

        {/* PoC kolaylığı: demo hesaplar. Gerçek dağıtımda kaldırılmalıdır. */}
        <details className="mt-4 rounded-lg bg-white/10 px-4 py-3 text-xs text-brand-50 ring-1 ring-white/20">
          <summary className="cursor-pointer font-medium text-white">
            Demo hesapları (yalnızca kavram kanıtı)
          </summary>
          <table className="mt-2 w-full">
            <tbody className="[&_td]:py-0.5">
              <tr>
                <td className="pr-3 font-mono">admin</td>
                <td className="pr-3 font-mono text-brand-200">admin123</td>
                <td>Sistem yöneticisi</td>
              </tr>
              <tr>
                <td className="pr-3 font-mono">ceyhan.admin</td>
                <td className="pr-3 font-mono text-brand-200">admin123</td>
                <td>Yerleşke yöneticisi</td>
              </tr>
              <tr>
                <td className="pr-3 font-mono">ceyhan.kullanici</td>
                <td className="pr-3 font-mono text-brand-200">kullanici123</td>
                <td>Saha kullanıcısı</td>
              </tr>
              <tr>
                <td className="pr-3 font-mono">izleyici</td>
                <td className="pr-3 font-mono text-brand-200">viewer123</td>
                <td>Görüntüleyici</td>
              </tr>
            </tbody>
          </table>
        </details>
      </div>
    </div>
  )
}
