/**
 * Kenar Çubuğu, Üst Şerit ve Alt Bilgi
 * ======================================
 *
 * Düzen AdminLTE'nin klasik yönetim paneli desenini izler: solda sabit bir
 * koyu kenar çubuğu (marka + menü), üstte ince bir şerit (sayfa başlığı,
 * yerleşke seçici, kullanıcı). Yatay sekme şeridinden buna geçildi çünkü
 * menü on bir öğeye çıkınca yatay şerit kaydırma gerektiriyor ve sondaki
 * öğeler görünmez oluyordu; dikey liste hepsini aynı anda gösteriyor.
 *
 * Navigasyon kullanıcının rolüne göre daralır. Bu bir güvenlik önlemi
 * DEĞİLDİR (yetki denetimi sunucuda yapılır); amaç, kullanıcıyı kesin 403
 * alacağı sayfalara götürmemektir.
 *
 * Saha kullanıcısı yalnızca kendi portalını görür — analitik ekranlar bu
 * rol için hiç var olmadığından menüde de yer almaz.
 */

import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import {
  AlertTriangle,
  BarChart3,
  Building2,
  ClipboardList,
  History,
  Inbox,
  Layers,
  LayoutGrid,
  LogOut,
  Menu,
  PackagePlus,
  Settings2,
  ShoppingCart,
  UploadCloud,
  UserCheck,
} from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { useCatalogStore } from '../store/useCatalogStore'
import { useNotificationStore } from '../store/useNotificationStore'
import type { NotificationCounts } from '../types'
import { BotasLogo } from './BotasLogo'
import { NavBadge } from './NavBadge'
import { SiteSelector } from './SiteSelector'

/** Bir menü öğesinin hangi rollere görüneceği. */
type NavAccess = 'all' | 'analyst' | 'admin' | 'superAdmin'

interface NavItem {
  to: string
  label: string
  icon: typeof BarChart3
  access: NavAccess
  /**
   * Bu menü öğesinin rozetini hangi sayaç besliyor. Verilmezse rozet yok.
   * Sayaç adları backend'in `NotificationCounts` alanlarıyla birebir aynı.
   */
  badge?: keyof Omit<NotificationCounts, 'total'>
  /** Ekran okuyucuya okunan açıklama ("2 yanıtlanmamış talep"). */
  badgeLabel?: string
}

interface NavSection {
  title: string | null
  items: NavItem[]
}

/**
 * Menü bölümlere ayrıldı: on bir öğelik düz bir liste, hangi işin nerede
 * olduğunu aramayı zorlaştırıyordu. Başlıklar işlevsel gruplar kuruyor —
 * "izle", "yürüt", "yönet".
 */
const NAV_SECTIONS: NavSection[] = [
  {
    title: null,
    items: [{ to: '/taleplerim', label: 'Taleplerim', icon: Inbox, access: 'all' }],
  },
  {
    title: 'Analiz',
    items: [
      { to: '/genel-ozet', label: 'Genel Özet', icon: LayoutGrid, access: 'analyst' },
      { to: '/envanter', label: 'Envanter', icon: BarChart3, access: 'analyst' },
      { to: '/kok-neden', label: 'Kök Neden', icon: AlertTriangle, access: 'analyst' },
      { to: '/analiz', label: 'CSV Analizi', icon: UploadCloud, access: 'analyst' },
    ],
  },
  {
    title: 'Operasyon',
    items: [
      {
        to: '/talep-kuyrugu',
        label: 'Talep Kuyruğu',
        icon: ClipboardList,
        access: 'admin',
        badge: 'unanswered_tickets',
        badgeLabel: 'yanıtlanmamış talep',
      },
      {
        to: '/siparisler',
        label: 'Sipariş Takip',
        icon: ShoppingCart,
        access: 'analyst',
        badge: 'orders_awaiting_action',
        badgeLabel: 'karar bekleyen sipariş önerisi',
      },
      {
        to: '/siparisler/gecmis',
        label: 'Sipariş Geçmişi',
        icon: History,
        access: 'analyst',
      },
      {
        to: '/yonetim/stok-girisi',
        label: 'Stok Girişi',
        icon: PackagePlus,
        access: 'admin',
      },
    ],
  },
  {
    title: 'Yönetim',
    items: [
      { to: '/yonetim/kullanicilar', label: 'Kullanıcılar', icon: UserCheck, access: 'admin' },
      {
        to: '/yonetim/yeni-urun',
        label: 'Yeni Ürün Ekle',
        icon: PackagePlus,
        access: 'superAdmin',
      },
      {
        to: '/yonetim/katalog',
        label: 'Ürünler & Parametreler',
        icon: Settings2,
        access: 'superAdmin',
      },
      {
        to: '/yonetim/organizasyon',
        label: 'Kategori & Bölge',
        icon: Layers,
        access: 'superAdmin',
      },
    ],
  },
]

/** Adres → sayfa başlığı. Üst şeritteki başlık bundan üretilir. */
const PAGE_TITLES: Record<string, string> = Object.fromEntries(
  NAV_SECTIONS.flatMap((section) => section.items).map((item) => [item.to, item.label]),
)

function navClass({ isActive }: { isActive: boolean }): string {
  const base =
    'flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors'
  return isActive
    ? `${base} bg-white/15 text-white`
    : `${base} text-brand-100 hover:bg-white/10 hover:text-white`
}

// ---------------------------------------------------------------------------
// Kenar çubuğu
// ---------------------------------------------------------------------------

export function Sidebar({
  open,
  onNavigate,
}: {
  open: boolean
  onNavigate: () => void
}) {
  const user = useAuthStore((state) => state.user)
  const counts = useNotificationStore((state) => state.counts)

  // Saha kullanıcısı yalnızca 'all' öğelerini görür; görüntüleyici analitik
  // ekranları görür ama yönetim bağlantılarını görmez.
  const isPlainUser = user?.role === 'USER'
  const canSee = (item: NavItem) => {
    switch (item.access) {
      case 'all':
        return true
      case 'analyst':
        return !isPlainUser
      case 'admin':
        return Boolean(user?.is_admin)
      case 'superAdmin':
        return Boolean(user?.is_super_admin)
    }
  }

  const sections = NAV_SECTIONS.map((section) => ({
    ...section,
    items: section.items.filter(canSee),
  })).filter((section) => section.items.length > 0)

  return (
    <aside
      className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-brand-800 transition-transform lg:translate-x-0 ${
        open ? 'translate-x-0' : '-translate-x-full'
      }`}
    >
      {/* Marka */}
      <div className="flex items-center gap-3 border-b border-white/10 px-4 py-4">
        <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-white">
          <BotasLogo className="size-7" title="BOTAŞ" />
        </div>
        <div className="min-w-0">
          <p className="text-sm font-semibold text-white">BOTAŞ</p>
          <p className="truncate text-[11px] text-brand-200">
            Akıllı Envanter Sistemi
          </p>
        </div>
      </div>

      {/* Menü */}
      <nav
        className="thin-scroll flex-1 overflow-y-auto px-3 py-4"
        aria-label="Ana menü"
      >
        {sections.map((section) => (
          <div key={section.title ?? 'ana'} className="mb-4 last:mb-0">
            {section.title && (
              <p className="mb-1.5 px-3 text-[11px] font-semibold tracking-wider text-brand-300 uppercase">
                {section.title}
              </p>
            )}
            <ul className="space-y-0.5">
              {section.items.map((item) => (
                <li key={item.to}>
                  <NavLink to={item.to} className={navClass} onClick={onNavigate}>
                    <item.icon className="size-4 shrink-0" aria-hidden="true" />
                    <span className="flex-1">{item.label}</span>
                    {item.badge && (
                      <NavBadge count={counts[item.badge]} label={item.badgeLabel} />
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      {/* Kullanıcı künyesi */}
      {user && (
        <div className="border-t border-white/10 px-4 py-3">
          <p className="truncate text-xs font-medium text-white">{user.full_name}</p>
          <p className="truncate text-[11px] text-brand-200">{user.role_label}</p>
          {user.site_name && (
            <p className="mt-1 flex items-center gap-1 truncate text-[11px] text-brand-300">
              <Building2 className="size-3 shrink-0" aria-hidden="true" />
              {user.site_name}
            </p>
          )}
        </div>
      )}
    </aside>
  )
}

// ---------------------------------------------------------------------------
// Üst şerit
// ---------------------------------------------------------------------------

export function Topbar({ onToggleSidebar }: { onToggleSidebar: () => void }) {
  const location = useLocation()
  const logout = useAuthStore((state) => state.logout)
  const outsideScope = useNotificationStore((state) => state.counts.outside_scope)
  const setSelectedSite = useCatalogStore((state) => state.setSelectedSite)

  const title = PAGE_TITLES[location.pathname] ?? 'Akıllı Envanter Sistemi'

  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white">
      <div className="flex items-center gap-3 px-4 py-3 sm:px-6">
        <button
          type="button"
          onClick={onToggleSidebar}
          className="cursor-pointer rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
          aria-label="Menüyü aç/kapat"
        >
          <Menu className="size-5" />
        </button>

        <h1 className="min-w-0 flex-1 truncate text-sm font-semibold text-slate-900">
          {title}
        </h1>

        {/* Rozetler seçili yerleşkeye göre daraltılıyor. Daraltma yüzünden
            görünmez kalan bekleyen iş varsa burada bildiriliyor: aksi halde
            sistem sessizce iş gizlemiş olurdu. Tıklanınca filtre kalkar. */}
        {outsideScope > 0 && (
          <button
            type="button"
            onClick={() => setSelectedSite(null)}
            title="Yerleşke filtresini kaldır"
            className="hidden shrink-0 cursor-pointer items-center gap-1.5 rounded-full bg-critical-50 px-2.5 py-1 text-[11px] font-medium text-critical-600 transition-colors hover:bg-critical-100 sm:inline-flex"
          >
            <Building2 className="size-3" aria-hidden="true" />
            Diğer yerleşkelerde {outsideScope} bekleyen iş
          </button>
        )}

        <SiteSelector compact />

        <button
          type="button"
          onClick={logout}
          title="Çıkış yap"
          className="cursor-pointer rounded-lg p-2 text-slate-500 transition-colors hover:bg-critical-50 hover:text-critical-600"
        >
          <LogOut className="size-4" aria-hidden="true" />
          <span className="sr-only">Çıkış yap</span>
        </button>
      </div>
    </header>
  )
}

// ---------------------------------------------------------------------------
// Kabuk
// ---------------------------------------------------------------------------

/**
 * Kenar çubuğu + üst şerit + içerik düzeni.
 *
 * Kenar çubuğu geniş ekranda sabit, dar ekranda kayarak açılıyor. Sayfa
 * değişince dar ekranda kendiliğinden kapanıyor — açık kalsaydı kullanıcı
 * gittiği sayfayı göremezdi.
 */
export function AppLayout({ children }: { children: React.ReactNode }) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const location = useLocation()

  useEffect(() => {
    setSidebarOpen(false)
  }, [location.pathname])

  return (
    <div className="min-h-screen bg-slate-100">
      <Sidebar open={sidebarOpen} onNavigate={() => setSidebarOpen(false)} />

      {/* Dar ekranda kenar çubuğu açıkken arkayı karartan katman. */}
      {sidebarOpen && (
        <button
          type="button"
          aria-label="Menüyü kapat"
          onClick={() => setSidebarOpen(false)}
          className="fixed inset-0 z-30 bg-slate-900/40 lg:hidden"
        />
      )}

      <div className="flex min-h-screen flex-col lg:pl-64">
        <Topbar onToggleSidebar={() => setSidebarOpen((open) => !open)} />
        <main className="flex-1 px-4 py-5 sm:px-6">
          <div className="mx-auto w-full max-w-[1500px]">{children}</div>
        </main>
        <Footer />
      </div>
    </div>
  )
}

export function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="px-4 py-5 sm:px-6">
        <p className="text-xs leading-relaxed text-slate-500">
          <span className="font-medium text-slate-600">PoC Notu:</span> Bu uygulamadaki tüm
          arıza, tüketim ve envanter verileri sentetiktir; gerçek BOTAŞ ekipman verisini
          temsil etmez (KVKK ve bilgi güvenliği politikalarına uyum amacıyla). Sistem gerçek
          veriyle kullanılmadan önce bakım/CMMS kayıtlarıyla yeniden kalibre edilmelidir.
        </p>
        <p className="mt-2 text-xs text-slate-400">
          Marmara Üniversitesi Endüstri Mühendisliği · BOTAŞ IT Stajı · Kavram Kanıtı
        </p>
      </div>
    </footer>
  )
}
