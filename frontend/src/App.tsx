/**
 * Uygulama Kabuğu ve Yönlendirme
 * ================================
 *
 * Giriş ekranı kabuğun DIŞINDA (kendi tam ekran düzeni var); geri kalan
 * sayfalar kenar çubuğu + üst şerit içeren ortak kabuğu paylaşır.
 *
 * Kayıt (self-service) ekranı kaldırıldı: hesaplar yalnızca yönetici
 * tarafından açılır.
 *
 * Rollere göre iki ayrı arayüz vardır:
 *
 *   * **Saha kullanıcısı (USER)** — yalnızca `/taleplerim`. Analitik ve
 *     yönetim sayfaları menüde görünmez, adres çubuğundan girilse bile
 *     kendi portalına yönlendirilir.
 *   * **Yönetici / görüntüleyici** — tam pano.
 *
 * Referans veriler (yerleşke listesi, kategoriler) kimlik doğrulandıktan
 * SONRA bir kez yüklenir — her sayfanın ayrı ayrı çekmesi gereksiz istek
 * üretirdi.
 */

import { useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from './components/AppLayout'
import {
  ADMIN_HOME,
  RedirectPlainUser,
  RequireAdmin,
  RequireAuth,
  RequireSuperAdmin,
  USER_HOME,
} from './components/RouteGuard'
import { AdminCatalogPage } from './pages/AdminCatalogPage'
import { AdminOrgPage } from './pages/AdminOrgPage'
import { NewProductPage } from './pages/NewProductPage'
import { AdminUsersPage } from './pages/AdminUsersPage'
import { AnalysisPage } from './pages/AnalysisPage'
import { InventoryPage } from './pages/InventoryPage'
import { LoginPage } from './pages/LoginPage'
import { MyTicketsPage } from './pages/MyTicketsPage'
import { OrderHistoryPage } from './pages/OrderHistoryPage'
import { OrdersPage } from './pages/OrdersPage'
import { OverviewPage } from './pages/OverviewPage'
import { RootCausePage } from './pages/RootCausePage'
import { StockEntryPage } from './pages/StockEntryPage'
import { TicketQueuePage } from './pages/TicketQueuePage'
import { useAuthStore } from './store/useAuthStore'
import { useCatalogStore } from './store/useCatalogStore'
import { POLL_INTERVAL_MS, useNotificationStore } from './store/useNotificationStore'

function AppShell({ children }: { children: React.ReactNode }) {
  const status = useAuthStore((state) => state.status)
  const loadReference = useCatalogStore((state) => state.loadReference)
  const sitesLoaded = useCatalogStore((state) => state.sites.length > 0)
  const refreshNotifications = useNotificationStore((state) => state.refresh)
  const selectedSiteId = useCatalogStore((state) => state.selectedSiteId)

  useEffect(() => {
    if (status === 'authenticated' && !sitesLoaded) void loadReference()
  }, [status, sitesLoaded, loadReference])

  // Bildirim rozetleri: açılışta bir kez, sonra düzenli aralıkla. Yoklama
  // gerekli çünkü sayaçları değiştiren olayların bir kısmı BAŞKA bir
  // kullanıcıdan gelir (sahadaki biri talep açtığında yöneticinin rozeti
  // kendiliğinden artmalı). Gerçek zamanlı taşıma (WebSocket/SSE) kapsam
  // dışı; iki COUNT sorgusu için dakikalık yoklama yeterli ve ucuz.
  //
  // `selectedSiteId` bağımlılıkta: yerleşke değiştiğinde rozet, ekrandaki
  // listeyle aynı kümeyi saymak için hemen yeniden çekilmeli — bir sonraki
  // yoklamaya kadar beklerse rozet bir dakika boyunca listeyle çelişir.
  useEffect(() => {
    if (status !== 'authenticated') return

    void refreshNotifications(selectedSiteId)
    const timer = window.setInterval(
      () => void refreshNotifications(selectedSiteId),
      POLL_INTERVAL_MS,
    )
    return () => window.clearInterval(timer)
  }, [status, refreshNotifications, selectedSiteId])

  return <AppLayout>{children}</AppLayout>
}

type Access = 'any' | 'noPlainUser' | 'admin' | 'superAdmin'

/**
 * Kimlik doğrulaması gerektiren, ortak kabuğu kullanan sayfa sarmalayıcısı.
 *
 * Yetki denetiminin sırası önemli: `RequireAuth` kabuğun DIŞINDA (giriş
 * yapılmamışsa kabuğu hiç kurmaya gerek yok, giriş ekranına gidilir), rol
 * denetimleri ise kabuğun İÇİNDE. Böylece yetkisi yetmeyen bir kullanıcı
 * mesajı navigasyonla birlikte görür ve başka bir sayfaya geçebilir —
 * aksi halde boş bir ekranda mahsur kalırdı.
 */
function Protected({
  children,
  access = 'any',
}: {
  children: React.ReactNode
  access?: Access
}) {
  let content = children

  if (access === 'superAdmin') content = <RequireSuperAdmin>{children}</RequireSuperAdmin>
  else if (access === 'admin') content = <RequireAdmin>{children}</RequireAdmin>
  else if (access === 'noPlainUser') content = <RedirectPlainUser>{children}</RedirectPlainUser>

  return (
    <RequireAuth>
      <AppShell>{content}</AppShell>
    </RequireAuth>
  )
}

/** Rolüne göre kullanıcının ana sayfası. */
function HomeRedirect() {
  const status = useAuthStore((state) => state.status)
  const role = useAuthStore((state) => state.user?.role)

  // Profil henüz yüklenmediyse karar verme; `RequireAuth` bekletir.
  if (status === 'unknown') return null
  if (status === 'anonymous') return <Navigate to="/giris" replace />

  return <Navigate to={role === 'USER' ? USER_HOME : ADMIN_HOME} replace />
}

function AppRoutes() {
  const bootstrap = useAuthStore((state) => state.bootstrap)

  // Açılışta saklanan jetonu doğrula. Yalnızca localStorage'a bakıp "giriş
  // yapılmış" varsaymak, süresi dolmuş jetonla her isteği 401 dönen bir
  // arayüz üretirdi.
  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

  return (
    <Routes>
      <Route path="/giris" element={<LoginPage />} />

      {/* --- Saha kullanıcısı portalı (her role açık) --- */}
      <Route
        path="/taleplerim"
        element={
          <Protected>
            <MyTicketsPage />
          </Protected>
        }
      />

      {/* --- Analitik pano: saha kullanıcısına kapalı --- */}
      <Route
        path="/genel-ozet"
        element={
          <Protected access="noPlainUser">
            <OverviewPage />
          </Protected>
        }
      />
      <Route
        path="/envanter"
        element={
          <Protected access="noPlainUser">
            <InventoryPage />
          </Protected>
        }
      />
      <Route
        path="/siparisler"
        element={
          <Protected access="noPlainUser">
            <OrdersPage />
          </Protected>
        }
      />
      <Route
        path="/siparisler/gecmis"
        element={
          <Protected access="noPlainUser">
            <OrderHistoryPage />
          </Protected>
        }
      />
      <Route
        path="/kok-neden"
        element={
          <Protected access="noPlainUser">
            <RootCausePage />
          </Protected>
        }
      />
      <Route
        path="/analiz"
        element={
          <Protected access="noPlainUser">
            <AnalysisPage />
          </Protected>
        }
      />

      {/* --- Yönetici --- */}
      <Route
        path="/talep-kuyrugu"
        element={
          <Protected access="admin">
            <TicketQueuePage />
          </Protected>
        }
      />
      <Route
        path="/yonetim/kullanicilar"
        element={
          <Protected access="admin">
            <AdminUsersPage />
          </Protected>
        }
      />
      <Route
        path="/yonetim/stok-girisi"
        element={
          <Protected access="admin">
            <StockEntryPage />
          </Protected>
        }
      />

      {/* --- Sistem yöneticisi: kurum geneli ayarlar --- */}
      <Route
        path="/yonetim/yeni-urun"
        element={
          <Protected access="superAdmin">
            <NewProductPage />
          </Protected>
        }
      />
      <Route
        path="/yonetim/katalog"
        element={
          <Protected access="superAdmin">
            <AdminCatalogPage />
          </Protected>
        }
      />
      <Route
        path="/yonetim/organizasyon"
        element={
          <Protected access="superAdmin">
            <AdminOrgPage />
          </Protected>
        }
      />

      <Route path="/" element={<HomeRedirect />} />
      {/* Bilinmeyen adresler role uygun ana sayfaya düşer. */}
      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  )
}
