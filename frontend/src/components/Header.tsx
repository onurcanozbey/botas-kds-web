/**
 * Üst Başlık, Navigasyon ve Alt Bilgi
 * =====================================
 *
 * Navigasyon kullanıcının rolüne göre daralır. Bu bir güvenlik önlemi
 * DEĞİLDİR (yetki denetimi sunucuda yapılır); amaç, kullanıcıyı kesin 403
 * alacağı sayfalara götürmemektir.
 *
 * Saha kullanıcısı yalnızca kendi portalını görür — analitik ekranlar bu
 * rol için hiç var olmadığından menüde de yer almaz.
 */

import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  BarChart3,
  ClipboardList,
  GaugeCircle,
  Inbox,
  LayoutGrid,
  LogOut,
  Menu,
  PackagePlus,
  Settings2,
  UploadCloud,
  UserCheck,
  X,
} from 'lucide-react'
import { useAuthStore } from '../store/useAuthStore'
import { useNotificationStore } from '../store/useNotificationStore'
import type { NotificationCounts } from '../types'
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

const NAV_ITEMS: NavItem[] = [
  { to: '/taleplerim', label: 'Taleplerim', icon: Inbox, access: 'all' },
  { to: '/genel-ozet', label: 'Genel Özet', icon: LayoutGrid, access: 'analyst' },
  { to: '/envanter', label: 'Envanter', icon: BarChart3, access: 'analyst' },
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
    icon: ClipboardList,
    access: 'analyst',
    badge: 'orders_awaiting_action',
    badgeLabel: 'karar bekleyen sipariş önerisi',
  },
  { to: '/kok-neden', label: 'Kök Neden', icon: AlertTriangle, access: 'analyst' },
  { to: '/analiz', label: 'CSV Analizi', icon: UploadCloud, access: 'analyst' },
  {
    to: '/yonetim/kullanicilar',
    label: 'Kullanıcı Onayları',
    icon: UserCheck,
    access: 'admin',
    badge: 'pending_users',
    badgeLabel: 'onay bekleyen kayıt',
  },
  { to: '/yonetim/stok-girisi', label: 'Stok Girişi', icon: PackagePlus, access: 'admin' },
  {
    to: '/yonetim/katalog',
    label: 'Katalog & Parametre',
    icon: Settings2,
    access: 'superAdmin',
  },
]

function navClass({ isActive }: { isActive: boolean }): string {
  const base =
    'flex items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors whitespace-nowrap'
  return isActive
    ? `${base} bg-white/15 text-white`
    : `${base} text-brand-100 hover:bg-white/10 hover:text-white`
}

export function Header() {
  const [menuOpen, setMenuOpen] = useState(false)
  const user = useAuthStore((state) => state.user)
  const logout = useAuthStore((state) => state.logout)
  const counts = useNotificationStore((state) => state.counts)

  // Saha kullanıcısı yalnızca 'all' öğelerini görür; görüntüleyici analitik
  // ekranları görür ama yönetim bağlantılarını görmez.
  const isPlainUser = user?.role === 'USER'
  const visibleItems = NAV_ITEMS.filter((item) => {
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
  })

  return (
    <header className="bg-brand-800 text-white">
      <div className="mx-auto max-w-[1600px] px-6">
        {/* Üst satır: kimlik + yerleşke + kullanıcı */}
        <div className="flex flex-wrap items-center justify-between gap-4 py-3">
          <div className="flex items-center gap-3">
            <div className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/10 ring-1 ring-white/15">
              <GaugeCircle className="size-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h1 className="text-sm leading-tight font-semibold sm:text-base">
                IT Donanım Güvenilirliği ve Dinamik Stok Optimizasyonu
              </h1>
              <p className="mt-0.5 flex items-center gap-1.5 text-xs text-brand-100">
                <Activity className="size-3" aria-hidden="true" />
                Weibull + EOQ tabanlı karar destek sistemi
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <SiteSelector />

            {user && (
              <div className="flex items-center gap-2">
                <div className="hidden text-right sm:block">
                  <p className="text-xs font-medium text-white">{user.full_name}</p>
                  <p className="text-[11px] text-brand-200">{user.role_label}</p>
                </div>
                <button
                  type="button"
                  onClick={logout}
                  title="Çıkış yap"
                  className="cursor-pointer rounded-lg p-2 text-brand-100 transition-colors hover:bg-white/10 hover:text-white"
                >
                  <LogOut className="size-4" aria-hidden="true" />
                  <span className="sr-only">Çıkış yap</span>
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={() => setMenuOpen((open) => !open)}
              className="cursor-pointer rounded-lg p-2 text-brand-100 hover:bg-white/10 lg:hidden"
              aria-label="Menüyü aç/kapat"
            >
              {menuOpen ? <X className="size-5" /> : <Menu className="size-5" />}
            </button>
          </div>
        </div>

        {/* Alt satır: navigasyon */}
        <nav
          className={`thin-scroll gap-1 overflow-x-auto pb-2 lg:flex ${
            menuOpen ? 'flex flex-col pb-3' : 'hidden'
          }`}
        >
          {visibleItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={navClass}
              onClick={() => setMenuOpen(false)}
            >
              <item.icon className="size-4 shrink-0" aria-hidden="true" />
              {item.label}
              {item.badge && (
                <NavBadge count={counts[item.badge]} label={item.badgeLabel} />
              )}
            </NavLink>
          ))}
        </nav>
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
