/**
 * Rota Koruması
 * ==============
 *
 * Üç katman:
 *
 * * `RequireAuth` — giriş yapılmamışsa giriş ekranına yönlendirir ve
 *   kullanıcının gitmek istediği adresi saklar (giriş sonrası oraya döner).
 * * `RequireAdmin` — kimliği doğru ama yetkisi yetmiyorsa yönlendirme
 *   YAPMAZ, açık bir "yetkiniz yok" mesajı gösterir. Görüntüleyiciyi giriş
 *   ekranına atmak yanıltıcı olurdu: zaten giriş yapmış durumda.
 * * `RequireSuperAdmin` — yalnızca sistem yöneticisine açık sayfalar
 *   (denetim kaydı, katalog/parametre yönetimi).
 *
 * Saha kullanıcısı (USER) için farklı davranıyoruz: yetkisiz analitik
 * sayfaya girmeye çalıştığında mesaj göstermek yerine kendi portalına
 * YÖNLENDİRİYORUZ. Bu rolün o sayfalara erişimi hiç olmayacağı için mesaj
 * göstermek, kullanıcıya var olmayan bir yetkiyi hatırlatmak olurdu.
 *
 * Açılışta `status === 'unknown'` iken hiçbir karar verilmez; saklanan
 * jeton doğrulanana kadar beklenir. Aksi halde sayfa her yenilendiğinde
 * kullanıcı bir an giriş ekranını görürdü.
 *
 * Bunların hiçbiri güvenlik sınırı DEĞİLDİR — yetki denetimi sunucuda
 * yapılır. Buradaki amaç, kullanıcıyı kesin 403 alacağı ekranlara
 * götürmemektir.
 */

import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { ShieldAlert } from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { Spinner } from './ui'

/** Saha kullanıcısının varsayılan sayfası. */
export const USER_HOME = '/taleplerim'
/** Yönetici ve görüntüleyicinin varsayılan sayfası. */
export const ADMIN_HOME = '/genel-ozet'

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

function AccessDenied({ title, message }: { title: string; message: string }) {
  return (
    <div className="mx-auto max-w-2xl py-10">
      <div className="card flex flex-col items-center gap-3 px-6 py-12 text-center">
        <ShieldAlert className="size-10 text-caution-500" aria-hidden="true" />
        <h2 className="text-base font-semibold text-slate-900">{title}</h2>
        <p className="max-w-md text-sm text-slate-600">{message}</p>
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
 * Saha kullanıcısını analitik ekranlardan uzak tutar.
 *
 * Yönlendirme (mesaj değil) tercih edildi: bu rol için o sayfalar hiç
 * mevcut değil, dolayısıyla "yetkiniz yok" demek, olmayan bir yetkinin
 * varlığını ima ederdi. Yönetici ve görüntüleyici etkilenmez.
 */
export function RedirectPlainUser({ children }: { children: ReactNode }) {
  const role = useAuthStore((state) => state.user?.role)

  if (role === 'USER') return <Navigate to={USER_HOME} replace />

  return <>{children}</>
}

/**
 * Yalnızca rol denetimi yapar; kimlik denetimini çağıranın (`RequireAuth`)
 * zaten yaptığı varsayılır. Bu bileşen sayfa kabuğunun İÇİNDE kullanılır,
 * dolayısıyla mesaj gösterirken navigasyon erişilebilir kalır.
 */
export function RequireAdmin({ children }: { children: ReactNode }) {
  const user = useAuthStore((state) => state.user)

  if (user?.role === 'USER') return <Navigate to={USER_HOME} replace />

  if (!user?.is_admin) {
    return (
      <AccessDenied
        title="Bu sayfa için yönetici yetkisi gerekiyor"
        message="Görüntüleyici rolüyle giriş yaptınız. Talep karşılama, stok girişi ve sipariş yürütme yalnızca yönetici hesaplarıyla yapılabilir."
      />
    )
  }

  return <>{children}</>
}

/** Katalog/parametre ve denetim kaydı gibi kurum geneli ayarlar. */
export function RequireSuperAdmin({ children }: { children: ReactNode }) {
  const user = useAuthStore((state) => state.user)

  if (user?.role === 'USER') return <Navigate to={USER_HOME} replace />

  if (!user?.is_super_admin) {
    return (
      <AccessDenied
        title="Bu sayfa sistem yöneticisine özeldir"
        message="Katalog kalemleri ve kategori parametreleri kurum geneli ayarlardır; tek bir yerleşkeden değiştirilemez."
      />
    )
  }

  return <>{children}</>
}
