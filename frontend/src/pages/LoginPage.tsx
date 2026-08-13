/**
 * Giriş Ekranı
 * =============
 *
 * Kimliği doğrulanmamış kullanıcı buraya yönlendirilir. Giriş başarılı
 * olduğunda, kullanıcının gitmek istediği sayfaya (varsa) geri döner —
 * her seferinde ana sayfaya atmak, derin bağlantıları (deep link)
 * kullanılamaz hale getirirdi.
 */

import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { GaugeCircle, LogIn } from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { ErrorBanner, Spinner } from '../components/ui'

interface LocationState {
  from?: string
}

export function LoginPage() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  const navigate = useNavigate()
  const location = useLocation()

  const login = useAuthStore((state) => state.login)
  const loading = useAuthStore((state) => state.loading)
  const error = useAuthStore((state) => state.error)
  const clearError = useAuthStore((state) => state.clearError)
  const status = useAuthStore((state) => state.status)

  const redirectTo = (location.state as LocationState | null)?.from ?? '/genel-ozet'

  // Zaten giriş yapılmışsa (ör. geri düğmesiyle gelindi) içeri al.
  useEffect(() => {
    if (status === 'authenticated') navigate(redirectTo, { replace: true })
  }, [status, navigate, redirectTo])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    const success = await login(username.trim(), password)
    if (success) navigate(redirectTo, { replace: true })
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center gap-3 text-center">
          <div className="grid size-14 place-items-center rounded-xl bg-brand-700 text-white">
            <GaugeCircle className="size-8" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-slate-900">
              IT Donanım Güvenilirliği ve Stok Optimizasyonu
            </h1>
            <p className="mt-1 text-sm text-slate-500">Karar Destek Sistemi</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="card space-y-4 p-6">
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
              onChange={(event) => {
                setUsername(event.target.value)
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
              onChange={(event) => {
                setPassword(event.target.value)
                if (error) clearError()
              }}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
          </div>

          {error && <ErrorBanner message={error} />}

          <button type="submit" disabled={loading} className="btn-primary w-full">
            {loading ? <Spinner /> : <LogIn className="size-4" aria-hidden="true" />}
            {loading ? 'Giriş yapılıyor…' : 'Giriş Yap'}
          </button>
        </form>

        {/* PoC kolaylığı: demo hesaplar görünür. Gerçek dağıtımda kaldırılır. */}
        <div className="mt-4 rounded-lg border border-slate-200 bg-white/60 px-4 py-3 text-xs text-slate-600">
          <p className="mb-1 font-medium text-slate-700">Demo hesapları</p>
          <p>
            Yönetici: <code>admin</code> / <code>admin123</code>
          </p>
          <p>
            Görüntüleyici: <code>izleyici</code> / <code>viewer123</code>
          </p>
        </div>
      </div>
    </div>
  )
}
