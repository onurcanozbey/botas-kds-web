/**
 * Kullanıcı Onayları
 * ====================
 *
 * Bekleyen kayıtların karara bağlandığı ekran. Onay zinciri sunucuda
 * uygulanır; burada yalnızca görünür kılınır:
 *
 *   * Yerleşke yöneticisi → yalnızca kendi yerleşkesindeki KULLANICI
 *     kayıtlarını görür ve onaylar.
 *   * Sistem yöneticisi → hepsini görür; yerleşke yöneticisi kayıtlarını
 *     yalnızca o onaylayabilir.
 *
 * "Rolü değiştirerek onayla" seçeneği bilinçli: birisi yönetici olarak
 * kaydolmuş olabilir ama sistem yöneticisi onu saha kullanıcısı olarak
 * onaylamak isteyebilir. Reddetmek yerine doğru role indirmek, kişiyi
 * yeniden kayıt yapmaya zorlamaz.
 */

import { useCallback, useEffect, useState } from 'react'
import { Check, RefreshCw, UserCheck, UserX, Users } from 'lucide-react'
import { fetchManagedUsers, reviewUser, toErrorMessage } from '../api/client'
import { Card, EmptyState, ErrorBanner, Spinner } from '../components/ui'
import { formatDateTime, ROLE_BADGE, USER_STATUS_BADGE } from '../lib/labels'
import { useAuthStore } from '../store/useAuthStore'
import { useNotificationStore } from '../store/useNotificationStore'
import type { PendingUser, UserStatus } from '../types'

const STATUS_TABS: Array<{ value: UserStatus | null; label: string }> = [
  { value: 'PENDING', label: 'Onay bekleyen' },
  { value: 'ACTIVE', label: 'Etkin' },
  { value: 'REJECTED', label: 'Reddedilen' },
  { value: null, label: 'Tümü' },
]

export function AdminUsersPage() {
  const currentUser = useAuthStore((state) => state.user)
  const refreshNotifications = useNotificationStore((state) => state.refresh)

  const [users, setUsers] = useState<PendingUser[]>([])
  const [statusTab, setStatusTab] = useState<UserStatus | null>('PENDING')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  /** Karar formu açık olan kaydın kimliği. */
  const [activeId, setActiveId] = useState<number | null>(null)
  const [note, setNote] = useState('')
  const [overrideRole, setOverrideRole] = useState<'USER' | 'SITE_ADMIN' | ''>('')
  const [pending, setPending] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setUsers(await fetchManagedUsers(statusTab ?? undefined))
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [statusTab])

  useEffect(() => {
    void load()
  }, [load])

  const resetForm = () => {
    setActiveId(null)
    setNote('')
    setOverrideRole('')
  }

  const decide = async (user: PendingUser, approve: boolean) => {
    setPending(true)
    setError(null)
    try {
      await reviewUser(user.id, {
        approve,
        note: note.trim() || null,
        override_role: overrideRole || null,
      })
      setNotice(
        approve
          ? `${user.full_name} onaylandı; artık giriş yapabilir.`
          : `${user.full_name} kaydı reddedildi.`,
      )
      resetForm()
      await load()
      // Navigasyondaki "onay bekleyen" rozeti de düşmeli; aksi halde
      // kullanıcı az önce karara bağladığı kaydın hâlâ beklediğini sanır.
      void refreshNotifications()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  const pendingCount = users.filter((u) => u.status === 'PENDING').length

  return (
    <div className="space-y-5">
      {notice && (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-lg border border-healthy-200 bg-healthy-50 px-4 py-3 text-sm text-healthy-800"
        >
          {notice}
          <button
            type="button"
            onClick={() => setNotice(null)}
            className="cursor-pointer text-xs text-healthy-700 underline"
          >
            kapat
          </button>
        </div>
      )}
      {error && <ErrorBanner message={error} onRetry={() => void load()} />}

      <Card
        title="Kullanıcı Onayları"
        subtitle={
          currentUser?.is_super_admin
            ? 'Tüm yerleşkelerin kayıtları. Yerleşke yöneticisi kayıtlarını yalnızca siz onaylayabilirsiniz.'
            : `${currentUser?.site_name ?? 'Yerleşkeniz'} için bekleyen kullanıcı kayıtları.`
        }
        actions={
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="btn-secondary py-1.5 text-xs"
          >
            {loading ? <Spinner /> : <RefreshCw className="size-3.5" aria-hidden="true" />}
            Yenile
          </button>
        }
      >
        <div className="mb-4 flex flex-wrap gap-1">
          {STATUS_TABS.map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => {
                setStatusTab(tab.value)
                resetForm()
              }}
              className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                statusTab === tab.value
                  ? 'bg-brand-600 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {tab.label}
              {tab.value === 'PENDING' && statusTab === 'PENDING' && pendingCount > 0 && (
                <span className="ml-1.5 tabular">{pendingCount}</span>
              )}
            </button>
          ))}
        </div>

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
            <Spinner /> Kayıtlar yükleniyor…
          </div>
        ) : users.length === 0 ? (
          <EmptyState
            icon={<Users className="size-10" />}
            title="Bu filtrede kayıt yok"
            description={
              statusTab === 'PENDING'
                ? 'Onay bekleyen bir kayıt bulunmuyor.'
                : undefined
            }
          />
        ) : (
          <ul className="divide-y divide-slate-100">
            {users.map((user) => {
              const isPending = user.status === 'PENDING'
              const expanded = activeId === user.id

              return (
                <li key={user.id} className="py-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-medium text-slate-900">
                          {user.full_name}
                        </span>
                        <span className="font-mono text-xs text-slate-400">
                          {user.username}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            ROLE_BADGE[user.role] ?? ''
                          }`}
                        >
                          {user.role_label}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            USER_STATUS_BADGE[user.status] ?? ''
                          }`}
                        >
                          {user.status_label}
                        </span>
                      </div>
                      <p className="mt-1 text-xs text-slate-500">
                        {user.site_name ?? 'Yerleşke atanmamış'}
                        {user.title && ` · ${user.title}`}
                        {user.email && ` · ${user.email}`}
                        {user.phone && ` · ${user.phone}`}
                      </p>
                      <p className="mt-0.5 text-xs text-slate-400">
                        Kayıt: {formatDateTime(user.created_at)}
                        {user.reviewed_by &&
                          ` · ${user.reviewed_by} tarafından ${formatDateTime(user.reviewed_at)}`}
                      </p>
                      {user.review_note && (
                        <p className="mt-1 rounded bg-slate-50 px-2 py-1 text-xs text-slate-600">
                          {user.review_note}
                        </p>
                      )}
                    </div>

                    {isPending && (
                      <button
                        type="button"
                        onClick={() => (expanded ? resetForm() : setActiveId(user.id))}
                        className="btn-secondary shrink-0 py-1.5 text-xs"
                      >
                        <Check className="size-3.5" aria-hidden="true" />
                        {expanded ? 'Vazgeç' : 'Karara bağla'}
                      </button>
                    )}
                  </div>

                  {expanded && (
                    <div className="mt-3 space-y-3 rounded-lg bg-slate-50 px-4 py-3">
                      {currentUser?.is_super_admin && (
                        <div>
                          <label className="mb-1 block text-xs font-medium text-slate-700">
                            Rolü değiştirerek onayla (isteğe bağlı)
                          </label>
                          <select
                            value={overrideRole}
                            onChange={(e) =>
                              setOverrideRole(e.target.value as 'USER' | 'SITE_ADMIN' | '')
                            }
                            className="cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
                          >
                            <option value="">Talep ettiği rolle onayla</option>
                            <option value="USER">Saha Kullanıcısı olarak onayla</option>
                            <option value="SITE_ADMIN">
                              Yerleşke Yöneticisi olarak onayla
                            </option>
                          </select>
                        </div>
                      )}

                      <div>
                        <label className="mb-1 block text-xs font-medium text-slate-700">
                          Karar notu
                        </label>
                        <textarea
                          rows={2}
                          value={note}
                          onChange={(e) => setNote(e.target.value)}
                          placeholder="Örn. Birim amiri teyit etti."
                          className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                        />
                      </div>

                      <div className="flex gap-2">
                        <button
                          type="button"
                          disabled={pending}
                          onClick={() => void decide(user, true)}
                          className="btn-primary py-1.5 text-xs"
                        >
                          {pending ? <Spinner /> : <UserCheck className="size-3.5" />}
                          Onayla
                        </button>
                        <button
                          type="button"
                          disabled={pending}
                          onClick={() => void decide(user, false)}
                          className="btn-secondary py-1.5 text-xs"
                        >
                          <UserX className="size-3.5" aria-hidden="true" />
                          Reddet
                        </button>
                      </div>
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </Card>
    </div>
  )
}
