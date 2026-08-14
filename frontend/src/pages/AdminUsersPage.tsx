/**
 * Kullanıcı Yönetimi
 * ====================
 *
 * Hesapların açıldığı, düzenlendiği ve askıya alındığı ekran. Kendi kaydını
 * oluşturma akışı kaldırıldı: yönetici hesabı açar, rolü seçer ve şifreyi
 * kullanıcıya kendisi iletir.
 *
 * Yetki sınırı sunucuda uygulanır; burada yalnızca görünür kılınır:
 *
 *   * Yerleşke yöneticisi → yalnızca kendi biriminde, yalnızca saha
 *     kullanıcısı açabilir.
 *   * Sistem yöneticisi → her birimde, her rolde.
 *
 * Şifre alanı düzenleme formunda BOŞ başlar ve boş bırakıldığında mevcut
 * şifre korunur. Kullanıcının şifresini görüntülemek mümkün değildir (yalnızca
 * özeti saklanıyor); yönetici ancak yenisini atayabilir.
 */

import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  KeyRound,
  Pencil,
  RefreshCw,
  Search,
  Trash2,
  UserPlus,
  UserX,
  Users,
} from 'lucide-react'
import {
  createUser,
  deleteUser,
  fetchManagedUsers,
  suspendUser,
  toErrorMessage,
  updateUser,
} from '../api/client'
import { SiteSelectField } from '../components/SiteSelectField'
import { Card, EmptyState, ErrorBanner, Spinner } from '../components/ui'
import { formatDateTime, ROLE_BADGE, USER_STATUS_BADGE } from '../lib/labels'
import { useAuthStore } from '../store/useAuthStore'
import { useCatalogStore } from '../store/useCatalogStore'
import type { ManagedUser, UserRole, UserStatus } from '../types'

/** Asgari şifre uzunluğu — backend `schemas.py` ile aynı olmalı. */
const MIN_PASSWORD_LENGTH = 8

const ROLE_OPTIONS: Array<{ value: UserRole; label: string; hint: string }> = [
  {
    value: 'USER',
    label: 'Saha Kullanıcısı',
    hint: 'Talep açar ve kendi taleplerini izler. Bir birime bağlı olmalıdır.',
  },
  {
    value: 'SITE_ADMIN',
    label: 'Yerleşke Yöneticisi',
    hint: 'Kendi biriminin taleplerini karşılar, sipariş yürütür, stok girer.',
  },
  {
    value: 'VIEWER',
    label: 'Görüntüleyici',
    hint: 'Tüm analitik ekranları okur, hiçbir değişiklik yapamaz.',
  },
  {
    value: 'SUPER_ADMIN',
    label: 'Sistem Yöneticisi',
    hint: 'Kurum geneli ayarlar dahil her şeye erişir.',
  },
]

/** Bu roller bir birime bağlanmaz — backend'deki kuralın aynısı. */
const SITE_OPTIONAL_ROLES: UserRole[] = ['SUPER_ADMIN', 'VIEWER']

const STATUS_TABS: Array<{ value: UserStatus | null; label: string }> = [
  { value: null, label: 'Tümü' },
  { value: 'ACTIVE', label: 'Etkin' },
  { value: 'SUSPENDED', label: 'Askıda' },
]

interface FormState {
  username: string
  full_name: string
  email: string
  title: string
  phone: string
  password: string
  role: UserRole
  site_id: number | null
}

const EMPTY_FORM: FormState = {
  username: '',
  full_name: '',
  email: '',
  title: '',
  phone: '',
  password: '',
  role: 'USER',
  site_id: null,
}

export function AdminUsersPage() {
  const currentUser = useAuthStore((state) => state.user)
  const sites = useCatalogStore((state) => state.sites)

  const [users, setUsers] = useState<ManagedUser[]>([])
  const [statusTab, setStatusTab] = useState<UserStatus | null>(null)
  const [search, setSearch] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  const [form, setForm] = useState<FormState>(EMPTY_FORM)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [formOpen, setFormOpen] = useState(false)

  const isSuperAdmin = Boolean(currentUser?.is_super_admin)

  // Yerleşke yöneticisi yalnızca saha kullanıcısı açabilir; başka bir rol
  // sunucuda 403 döneceği için listede hiç gösterilmiyor.
  const roleOptions = isSuperAdmin
    ? ROLE_OPTIONS
    : ROLE_OPTIONS.filter((r) => r.value === 'USER')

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

  // Yerleşke yöneticisi için birim seçimi sabit: kendi birimi. Sunucu zaten
  // başkasını reddediyor, formda sormak boşuna bir adım olurdu.
  useEffect(() => {
    if (!isSuperAdmin && currentUser?.site_id != null) {
      setForm((f) => (f.site_id === null ? { ...f, site_id: currentUser.site_id } : f))
    }
  }, [isSuperAdmin, currentUser?.site_id])

  const visible = useMemo(() => {
    const term = search.trim().toLocaleLowerCase('tr')
    if (!term) return users
    return users.filter((u) =>
      [u.username, u.full_name, u.email ?? '', u.site_name ?? '']
        .join(' ')
        .toLocaleLowerCase('tr')
        .includes(term),
    )
  }, [users, search])

  const siteRequired = !SITE_OPTIONAL_ROLES.includes(form.role)
  const canSubmit =
    !pending &&
    form.username.trim().length >= 3 &&
    form.full_name.trim().length >= 3 &&
    (!siteRequired || form.site_id !== null) &&
    // Düzenlemede şifre boş bırakılabilir (mevcut korunur); yeni hesapta zorunlu.
    (editingId !== null
      ? form.password === '' || form.password.length >= MIN_PASSWORD_LENGTH
      : form.password.length >= MIN_PASSWORD_LENGTH)

  const resetForm = () => {
    setForm({
      ...EMPTY_FORM,
      site_id: isSuperAdmin ? null : (currentUser?.site_id ?? null),
    })
    setEditingId(null)
    setFormOpen(false)
  }

  const startEdit = (user: ManagedUser) => {
    setForm({
      username: user.username,
      full_name: user.full_name,
      email: user.email ?? '',
      title: user.title ?? '',
      phone: user.phone ?? '',
      password: '',
      role: user.role,
      site_id: user.site_id,
    })
    setEditingId(user.id)
    setFormOpen(true)
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!canSubmit) return

    setPending(true)
    setError(null)
    try {
      if (editingId !== null) {
        await updateUser(editingId, {
          full_name: form.full_name.trim(),
          email: form.email.trim() || null,
          title: form.title.trim() || null,
          phone: form.phone.trim() || null,
          role: form.role,
          site_id: form.site_id ?? undefined,
          ...(form.password ? { password: form.password } : {}),
        })
        setNotice(
          form.password
            ? `${form.full_name} güncellendi ve şifresi sıfırlandı.`
            : `${form.full_name} güncellendi.`,
        )
      } else {
        await createUser({
          username: form.username.trim(),
          full_name: form.full_name.trim(),
          email: form.email.trim() || null,
          title: form.title.trim() || null,
          phone: form.phone.trim() || null,
          password: form.password,
          role: form.role,
          site_id: form.site_id,
        })
        setNotice(
          `${form.full_name} hesabı açıldı. Şifreyi kullanıcıya iletmeyi unutmayın.`,
        )
      }
      resetForm()
      await load()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  const handleSuspend = async (user: ManagedUser) => {
    setPending(true)
    setError(null)
    try {
      await suspendUser(user.id)
      setNotice(`${user.full_name} askıya alındı; artık giriş yapamaz.`)
      await load()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  // Silme geri alınamaz, o yüzden onay isteniyor. Askıya alma için onay
  // sorulmuyor: o işlem geri alınabilir ve her tıklamada onay istemek
  // uyarıyı anlamsızlaştırırdı.
  const handleDelete = async (user: ManagedUser) => {
    const onay = window.confirm(
      `${user.full_name} (${user.username}) hesabı kalıcı olarak silinecek. ` +
        'Bu işlem geri alınamaz.\n\nHesabı geçici olarak kapatmak istiyorsanız ' +
        '"Askıya al" seçeneğini kullanın.',
    )
    if (!onay) return

    setPending(true)
    setError(null)
    try {
      await deleteUser(user.id)
      setNotice(`${user.full_name} hesabı silindi.`)
      await load()
    } catch (err) {
      // Geçmişi olan hesap silinemiyor; sunucu bunu 409 ile ve gerekçesiyle
      // söylüyor, mesajı olduğu gibi gösteriyoruz.
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

  const handleReactivate = async (user: ManagedUser) => {
    setPending(true)
    setError(null)
    try {
      await updateUser(user.id, { status: 'ACTIVE' })
      setNotice(`${user.full_name} yeniden etkinleştirildi.`)
      await load()
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setPending(false)
    }
  }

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
      {error && <ErrorBanner message={error} />}

      {/* ---- Hesap formu ---- */}
      <Card
        title={editingId !== null ? 'Hesabı düzenle' : 'Yeni kullanıcı hesabı'}
        subtitle={
          isSuperAdmin
            ? 'Rolü siz belirlersiniz; şifreyi kullanıcıya iletmek size aittir.'
            : `${currentUser?.site_name ?? 'Biriminiz'} için saha kullanıcısı hesabı açabilirsiniz.`
        }
        actions={
          <button
            type="button"
            onClick={() => (formOpen ? resetForm() : setFormOpen(true))}
            className="btn-secondary py-1.5 text-xs"
          >
            <UserPlus className="size-3.5" aria-hidden="true" />
            {formOpen ? 'Vazgeç' : 'Hesap aç'}
          </button>
        }
      >
        {formOpen ? (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="u-username"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Kullanıcı adı <span className="text-critical-500">*</span>
                </label>
                <input
                  id="u-username"
                  required
                  minLength={3}
                  // Kullanıcı adı kimliğin anahtarı; değiştirmek geçmiş
                  // kayıtlardaki referansları anlamsızlaştırırdı.
                  disabled={editingId !== null}
                  value={form.username}
                  onChange={(e) => setForm({ ...form, username: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 disabled:bg-slate-100 disabled:text-slate-500"
                />
                {editingId !== null && (
                  <p className="mt-1 text-xs text-slate-500">
                    Kullanıcı adı değiştirilemez.
                  </p>
                )}
              </div>

              <div>
                <label
                  htmlFor="u-fullname"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Ad soyad <span className="text-critical-500">*</span>
                </label>
                <input
                  id="u-fullname"
                  required
                  minLength={3}
                  value={form.full_name}
                  onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div>
                <label
                  htmlFor="u-email"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  E-posta
                </label>
                <input
                  id="u-email"
                  type="email"
                  value={form.email}
                  onChange={(e) => setForm({ ...form, email: e.target.value })}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div>
                <label
                  htmlFor="u-title"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Görev / unvan
                </label>
                <input
                  id="u-title"
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder="Örn. Bakım Teknisyeni"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>

              <div>
                <label
                  htmlFor="u-role"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Rol <span className="text-critical-500">*</span>
                </label>
                <select
                  id="u-role"
                  value={form.role}
                  onChange={(e) => setForm({ ...form, role: e.target.value as UserRole })}
                  className="w-full cursor-pointer rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
                >
                  {roleOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                <p className="mt-1 text-xs text-slate-500">
                  {ROLE_OPTIONS.find((r) => r.value === form.role)?.hint}
                </p>
              </div>

              <div>
                <label
                  htmlFor="u-site"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Birim{' '}
                  {siteRequired && <span className="text-critical-500">*</span>}
                </label>
                <SiteSelectField
                  id="u-site"
                  sites={sites}
                  value={form.site_id}
                  onChange={(siteId) => setForm({ ...form, site_id: siteId })}
                  disabled={!isSuperAdmin || !siteRequired}
                  allOptionLabel={siteRequired ? undefined : 'Kurum geneli (birim yok)'}
                />
                {!siteRequired && (
                  <p className="mt-1 text-xs text-slate-500">
                    Bu rol kurum genelinde çalışır; birime bağlanmaz.
                  </p>
                )}
              </div>

              <div className="sm:col-span-2">
                <label
                  htmlFor="u-password"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  {editingId !== null ? 'Yeni şifre' : 'Şifre'}{' '}
                  {editingId === null && <span className="text-critical-500">*</span>}
                </label>
                <input
                  id="u-password"
                  type="text"
                  autoComplete="new-password"
                  minLength={editingId !== null ? 0 : MIN_PASSWORD_LENGTH}
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  placeholder={
                    editingId !== null
                      ? 'Boş bırakırsanız mevcut şifre korunur'
                      : `En az ${MIN_PASSWORD_LENGTH} karakter`
                  }
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm text-slate-900"
                />
                <p className="mt-1 flex items-start gap-1.5 text-xs text-slate-500">
                  <KeyRound className="mt-0.5 size-3 shrink-0" aria-hidden="true" />
                  {/* Şifre açık metin gösteriliyor: yöneticinin kullanıcıya
                      iletmesi gerekiyor ve yazdığını göremezse yanlış iletme
                      riski, omuz üstü okuma riskinden daha somut. */}
                  Şifre burada açık gösterilir; kullanıcıya iletip ilk girişte
                  değiştirmesini isteyin.
                </p>
              </div>
            </div>

            <button type="submit" disabled={!canSubmit} className="btn-primary">
              {pending ? <Spinner /> : <UserPlus className="size-4" aria-hidden="true" />}
              {editingId !== null ? 'Değişiklikleri kaydet' : 'Hesabı aç'}
            </button>
          </form>
        ) : (
          <p className="text-sm text-slate-500">
            Yeni bir hesap açmak için “Hesap aç” düğmesini kullanın.
          </p>
        )}
      </Card>

      {/* ---- Kullanıcı listesi ---- */}
      <Card
        title="Kullanıcılar"
        subtitle={
          isSuperAdmin
            ? 'Tüm birimlerin hesapları.'
            : `${currentUser?.site_name ?? 'Biriminiz'} saha kullanıcıları.`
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
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="flex flex-wrap gap-1">
            {STATUS_TABS.map((tab) => (
              <button
                key={tab.label}
                type="button"
                onClick={() => setStatusTab(tab.value)}
                className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                  statusTab === tab.value
                    ? 'bg-brand-600 text-white'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <label className="ml-auto flex items-center gap-2">
            <Search className="size-3.5 text-slate-400" aria-hidden="true" />
            <span className="sr-only">Kullanıcı ara</span>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Ad, kullanıcı adı veya birim ara"
              className="w-56 rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-900"
            />
          </label>
        </div>

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500">
            <Spinner /> Hesaplar yükleniyor…
          </div>
        ) : visible.length === 0 ? (
          <EmptyState
            icon={<Users className="size-10" />}
            title={search ? 'Aramaya uyan hesap yok' : 'Hesap bulunmuyor'}
          />
        ) : (
          <div className="thin-scroll overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-left text-xs text-slate-500">
                  <th className="px-3 py-2 font-medium">Kullanıcı</th>
                  <th className="px-3 py-2 font-medium">Rol</th>
                  <th className="px-3 py-2 font-medium">Birim</th>
                  <th className="px-3 py-2 font-medium">Durum</th>
                  <th className="px-3 py-2 font-medium">Son giriş</th>
                  <th className="px-3 py-2 font-medium">İşlem</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visible.map((user) => {
                  const isSelf = user.id === currentUser?.id
                  return (
                    <tr key={user.id} className="hover:bg-slate-50">
                      <td className="px-3 py-2">
                        <p className="font-medium text-slate-900">{user.full_name}</p>
                        <p className="font-mono text-xs text-slate-400">
                          {user.username}
                          {user.title && (
                            <span className="ml-1.5 font-sans text-slate-500">
                              · {user.title}
                            </span>
                          )}
                        </p>
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            ROLE_BADGE[user.role] ?? ''
                          }`}
                        >
                          {user.role_label}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-xs text-slate-600">
                        {user.site_name ?? '—'}
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            USER_STATUS_BADGE[user.status] ?? ''
                          }`}
                        >
                          {user.status_label}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-xs text-slate-500">
                        {formatDateTime(user.last_login_at)}
                      </td>
                      <td className="px-3 py-2">
                        <div className="flex gap-1">
                          <button
                            type="button"
                            onClick={() => startEdit(user)}
                            className="btn-secondary px-2 py-1 text-xs"
                            title="Düzenle veya şifre sıfırla"
                          >
                            <Pencil className="size-3" aria-hidden="true" />
                          </button>
                          {user.status === 'ACTIVE' ? (
                            <button
                              type="button"
                              disabled={pending || isSelf}
                              onClick={() => void handleSuspend(user)}
                              title={
                                isSelf
                                  ? 'Kendi hesabınızı askıya alamazsınız'
                                  : 'Hesabı askıya al'
                              }
                              className="btn-secondary px-2 py-1 text-xs"
                            >
                              <UserX className="size-3" aria-hidden="true" />
                            </button>
                          ) : (
                            <button
                              type="button"
                              disabled={pending}
                              onClick={() => void handleReactivate(user)}
                              className="btn-secondary px-2 py-1 text-xs"
                            >
                              Etkinleştir
                            </button>
                          )}
                          {/* Silme, askıya almadan görsel olarak ayrılıyor:
                              biri geri alınabilir, diğeri değil. */}
                          <button
                            type="button"
                            disabled={pending || isSelf}
                            onClick={() => void handleDelete(user)}
                            title={
                              isSelf
                                ? 'Kendi hesabınızı silemezsiniz'
                                : 'Hesabı kalıcı olarak sil'
                            }
                            className="cursor-pointer rounded-lg border border-critical-200 px-2 py-1 text-xs text-critical-600 transition-colors hover:bg-critical-50 disabled:cursor-not-allowed disabled:opacity-40"
                          >
                            <Trash2 className="size-3" aria-hidden="true" />
                            <span className="sr-only">Sil</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
