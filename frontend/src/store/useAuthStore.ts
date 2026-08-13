/**
 * Kimlik Durumu (Zustand)
 * =========================
 *
 * Jeton ve kullanıcı profili. Jeton `localStorage`'da saklanır ki sayfa
 * yenilendiğinde oturum kaybolmasın; açılışta `/api/auth/me` ile doğrulanır,
 * çünkü jetonun süresi kapalıyken dolmuş veya hesap devre dışı bırakılmış
 * olabilir. Yalnızca `localStorage`'a bakıp "giriş yapılmış" varsaymak,
 * kullanıcıyı her isteği 401 dönen bir arayüze sokardı.
 *
 * Güvenlik notu: jetonu localStorage'da tutmak XSS'e karşı httpOnly çereze
 * göre zayıftır. Bu bir PoC tercihi; kurumsal dağıtımda httpOnly + SameSite
 * çerez ve CSRF koruması önerilir (bkz. bilinen sınırlamalar).
 */

import { create } from 'zustand'
import { fetchCurrentUser, login as loginRequest, setAuthToken, toErrorMessage } from '../api/client'
import type { UserProfile } from '../types'
import { useNotificationStore } from './useNotificationStore'

const TOKEN_STORAGE_KEY = 'botas-kds-token'

export type AuthStatus = 'unknown' | 'authenticated' | 'anonymous'

interface AuthState {
  token: string | null
  user: UserProfile | null
  status: AuthStatus
  loading: boolean
  error: string | null

  /** Açılışta saklanan jetonu doğrular. */
  bootstrap: () => Promise<void>
  login: (username: string, password: string) => Promise<boolean>
  logout: () => void
  clearError: () => void
}

function readStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY)
  } catch {
    // Gizli sekmede veya depolama kapalıyken erişim istisna atabilir.
    return null
  }
}

function writeStoredToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_STORAGE_KEY, token)
    else localStorage.removeItem(TOKEN_STORAGE_KEY)
  } catch {
    // Depolama yoksa oturum yalnızca bu sekme boyunca yaşar; sorun değil.
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  token: null,
  user: null,
  status: 'unknown',
  loading: false,
  error: null,

  async bootstrap() {
    const stored = readStoredToken()
    if (!stored) {
      set({ status: 'anonymous' })
      return
    }

    setAuthToken(stored)
    try {
      const user = await fetchCurrentUser()
      set({ token: stored, user, status: 'authenticated' })
    } catch {
      // Jeton süresi dolmuş veya hesap kapatılmış: sessizce temizle.
      writeStoredToken(null)
      setAuthToken(null)
      set({ token: null, user: null, status: 'anonymous' })
    }
  },

  async login(username, password) {
    set({ loading: true, error: null })
    try {
      const response = await loginRequest(username, password)
      writeStoredToken(response.access_token)
      setAuthToken(response.access_token)
      set({
        token: response.access_token,
        user: response.user,
        status: 'authenticated',
        loading: false,
      })
      return true
    } catch (error) {
      set({ loading: false, error: toErrorMessage(error) })
      return false
    }
  },

  logout() {
    writeStoredToken(null)
    setAuthToken(null)
    // Rozetleri de sıfırla: sayılar kullanıcıya ve yerleşkesine özel.
    // Temizlenmezse bir sonraki kullanıcı, giriş anında öncekinin bekleyen
    // iş sayılarını görürdü.
    useNotificationStore.getState().reset()
    set({ token: null, user: null, status: 'anonymous', error: null })
  },

  clearError() {
    set({ error: null })
  },
}))

/** Bileşenlerin "bu kullanıcı yönetici mi?" sorusu için seçici. */
export const selectIsAdmin = (state: AuthState): boolean => Boolean(state.user?.is_admin)
