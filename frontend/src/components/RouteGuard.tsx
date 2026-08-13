/**
 * Rota Koruması
 * ==============
 *
 * İki katman:
 *
 * * `RequireAuth` — giriş yapılmamışsa giriş ekranına yönlendirir ve
 *   kullanıcının gitmek istediği adresi saklar (giriş sonrası oraya döner).
 * * `RequireAdmin` — kimliği doğru ama yetkisi yetmiyorsa yönlendirme
 *   YAPMAZ, açık bir "yetkiniz yok" mesajı gösterir. Görüntüleyiciyi giriş
 *   ekranına atmak yanıltıcı olurdu: zaten giriş yapmış durumda.
 *
 * Açılışta `status === 'unknown'` iken hiçbir karar verilmez; saklanan
 * jeton doğrulanana kadar beklenir. Aksi halde sayfa her yenilendiğinde
 * kullanıcı bir an giriş ekranını görürdü.
 */

import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { ShieldAlert } from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { Spinner } from './ui'

function FullPageSpinner() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100">
      <div className="flex items-center gap-3 text-slate-500">
        <Spinner className="size-5" />
        <span className="text-sm">Oturum denetleniyor…</span>
      </div>
    </div>
  )
}

export function RequireAuth({ children }: { children: ReactNode }) {
  const status = useAuthStore((state) => state.status)
  const location = useLocation()

  if (status === 'unknown') return <FullPageSpinner />

  if (status === 'anonymous') {
    return <Navigate to="/giris" replace state={{ from: location.pathname }} />
  }

  return <>{children}</>
}

/**
 * Yalnızca rol denetimi yapar; kimlik denetimini çağıranın (`RequireAuth`)
 * zaten yaptığı varsayılır. Bu bileşen sayfa kabuğunun İÇİNDE kullanılır,
 * dolayısıyla mesaj gösterirken navigasyon erişilebilir kalır.
 */
export function RequireAdmin({ children }: { children: ReactNode }) {
  const isAdmin = useAuthStore((state) => Boolean(state.user?.is_admin))

  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-2xl py-10">
        <div className="card flex flex-col items-center gap-3 px-6 py-12 text-center">
          <ShieldAlert className="size-10 text-caution-500" aria-hidden="true" />
          <h2 className="text-base font-semibold text-slate-900">
            Bu sayfa için yönetici yetkisi gerekiyor
          </h2>
          <p className="max-w-md text-sm text-slate-600">
            Görüntüleyici rolüyle giriş yaptınız. Kategori, parametre ve stok
            değişiklikleri yalnızca yönetici hesaplarıyla yapılabilir.
          </p>
        </div>
      </div>
    )
  }

  return <>{children}</>
}
