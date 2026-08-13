/**
 * Uygulama Kabuğu ve Yönlendirme
 * ================================
 *
 * Giriş ekranı kabuğun DIŞINDA (kendi tam ekran düzeni var); geri kalan
 * sayfalar başlık + navigasyon + alt bilgi içeren ortak kabuğu paylaşır.
 *
 * Referans veriler (yerleşke listesi, kategoriler) kimlik doğrulandıktan
 * SONRA bir kez yüklenir — her sayfanın ayrı ayrı çekmesi gereksiz istek
 * üretirdi.
 */

import { useEffect } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Footer, Header } from './components/Header'
import { RequireAdmin, RequireAuth } from './components/RouteGuard'
import { AdminCatalogPage } from './pages/AdminCatalogPage'
import { AnalysisPage } from './pages/AnalysisPage'
import { InventoryPage } from './pages/InventoryPage'
import { LoginPage } from './pages/LoginPage'
import { OrdersPage } from './pages/OrdersPage'
import { OverviewPage } from './pages/OverviewPage'
import { RootCausePage } from './pages/RootCausePage'
import { StockEntryPage } from './pages/StockEntryPage'
import { useAuthStore } from './store/useAuthStore'
import { useCatalogStore } from './store/useCatalogStore'

function AppShell({ children }: { children: React.ReactNode }) {
  const status = useAuthStore((state) => state.status)
  const loadReference = useCatalogStore((state) => state.loadReference)
  const sitesLoaded = useCatalogStore((state) => state.sites.length > 0)

  useEffect(() => {
    if (status === 'authenticated' && !sitesLoaded) void loadReference()
  }, [status, sitesLoaded, loadReference])

  return (
    <div className="flex min-h-screen flex-col bg-slate-100">
      <Header />
      <main className="mx-auto w-full max-w-[1600px] flex-1 px-6 py-6">{children}</main>
      <Footer />
    </div>
  )
}

/**
 * Kimlik doğrulaması gerektiren, ortak kabuğu kullanan sayfa sarmalayıcısı.
 *
 * Yetki denetiminin sırası önemli: `RequireAuth` kabuğun DIŞINDA (giriş
 * yapılmamışsa kabuğu hiç kurmaya gerek yok, giriş ekranına gidilir),
 * `RequireAdmin` ise kabuğun İÇİNDE. Böylece yetkisi yetmeyen bir
 * görüntüleyici, "yetkiniz yok" mesajını başlık ve navigasyonla birlikte
 * görür ve başka bir sayfaya geçebilir — aksi halde boş bir ekranda
 * mahsur kalırdı.
 */
function Protected({ children, adminOnly = false }: { children: React.ReactNode; adminOnly?: boolean }) {
  return (
    <RequireAuth>
      <AppShell>{adminOnly ? <RequireAdmin>{children}</RequireAdmin> : children}</AppShell>
    </RequireAuth>
  )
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

      <Route
        path="/genel-ozet"
        element={
          <Protected>
            <OverviewPage />
          </Protected>
        }
      />
      <Route
        path="/envanter"
        element={
          <Protected>
            <InventoryPage />
          </Protected>
        }
      />
      <Route
        path="/siparisler"
        element={
          <Protected>
            <OrdersPage />
          </Protected>
        }
      />
      <Route
        path="/kok-neden"
        element={
          <Protected>
            <RootCausePage />
          </Protected>
        }
      />
      <Route
        path="/analiz"
        element={
          <Protected>
            <AnalysisPage />
          </Protected>
        }
      />

      <Route
        path="/yonetim/stok-girisi"
        element={
          <Protected adminOnly>
            <StockEntryPage />
          </Protected>
        }
      />
      <Route
        path="/yonetim/katalog"
        element={
          <Protected adminOnly>
            <AdminCatalogPage />
          </Protected>
        }
      />

      <Route path="/" element={<Navigate to="/genel-ozet" replace />} />
      {/* Bilinmeyen adresler ana sayfaya düşer. */}
      <Route path="*" element={<Navigate to="/genel-ozet" replace />} />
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
