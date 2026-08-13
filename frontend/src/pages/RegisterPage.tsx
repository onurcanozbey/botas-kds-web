/**
 * Kayıt Sayfası
 * ==============
 *
 * Kullanıcı kendi hesabını oluşturur ama doğrudan erişim ALMAZ; kayıt
 * `PENDING` durumunda bekler ve yetkili bir yönetici onaylayana kadar giriş
 * yapılamaz. Onay zinciri:
 *
 *   * Saha kullanıcısı (USER)  → kendi yerleşkesinin yöneticisi onaylar.
 *   * Yerleşke yöneticisi      → yalnızca sistem yöneticisi onaylar.
 *
 * İkinci kural olmasaydı herkes kendini yönetici ilan edip sipariş
 * yürütebilirdi; bu yüzden form seçimi yalnızca bir TALEPTİR, onaylayan
 * merci değişir.
 *
 * Yerleşke listesi `/api/auth/sites` üzerinden kimlik doğrulamasız çekilir —
 * kayıt olmadan önce kullanıcının kendi birimini seçebilmesi gerekir.
 */

import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ArrowLeft,
  CheckCircle2,
  HardHat,
  Info,
  ShieldCheck,
  UserPlus,
} from 'lucide-react'
import { http, register, toErrorMessage } from '../api/client'
import { SiteSelectField } from '../components/SiteSelectField'
import { ErrorBanner, Spinner } from '../components/ui'
import type { RegisterResponse, Site } from '../types'

type RequestedRole = 'USER' | 'SITE_ADMIN'

const ROLE_CHOICES: Array<{
  value: RequestedRole
  label: string
  icon: typeof HardHat
  description: string
  approver: string
}> = [
  {
    value: 'USER',
    label: 'Saha Kullanıcısı',
    icon: HardHat,
    description:
      'Malzeme talebi açar, taleplerinin durumunu izler, kendi yerleşkesinin stok seviyesini görür.',
    approver: 'Yerleşke yöneticiniz onaylar',
  },
  {
    value: 'SITE_ADMIN',
    label: 'Yerleşke Yöneticisi',
    icon: ShieldCheck,
    description:
      'Gelen talepleri karşılar, sipariş yürütür, stok girişi yapar ve analiz ekranlarını kullanır.',
    approver: 'Yalnızca sistem yöneticisi onaylar',
  },
]

/** Şifre için asgari uzunluk — backend `schemas.py` ile aynı olmalı. */
const MIN_PASSWORD_LENGTH = 8

export function RegisterPage() {
  const navigate = useNavigate()

  const [sites, setSites] = useState<Site[]>([])
  const [sitesLoading, setSitesLoading] = useState(true)

  const [username, setUsername] = useState('')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [title, setTitle] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [passwordRepeat, setPasswordRepeat] = useState('')
  const [siteId, setSiteId] = useState<number | null>(null)
  const [requestedRole, setRequestedRole] = useState<RequestedRole>('USER')

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<RegisterResponse | null>(null)

  useEffect(() => {
    let cancelled = false
    // Kimlik doğrulamasız uç nokta; `client.ts` yardımcıları oturum
    // beklediğinden burada doğrudan http kullanılır.
    http
      .get<Site[]>('/auth/sites')
      .then(({ data }) => {
        if (!cancelled) setSites(data)
      })
      .catch((err) => {
        if (!cancelled) setError(toErrorMessage(err))
      })
      .finally(() => {
        if (!cancelled) setSitesLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  /** Sunucuya gitmeden yakalanabilecek tutarsızlıklar. */
  const validationError = useMemo(() => {
    if (password && password.length < MIN_PASSWORD_LENGTH) {
      return `Şifre en az ${MIN_PASSWORD_LENGTH} karakter olmalıdır.`
    }
    if (passwordRepeat && password !== passwordRepeat) {
      return 'Şifreler eşleşmiyor.'
    }
    return null
  }, [password, passwordRepeat])

  const canSubmit =
    !submitting &&
    !validationError &&
    username.trim().length >= 3 &&
    fullName.trim().length >= 3 &&
    email.trim().length > 0 &&
    password.length >= MIN_PASSWORD_LENGTH &&
    password === passwordRepeat &&
    siteId !== null

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!canSubmit || siteId === null) return

    setSubmitting(true)
    setError(null)
    try {
      const response = await register({
        username: username.trim(),
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        site_id: siteId,
        requested_role: requestedRole,
        title: title.trim() || null,
        phone: phone.trim() || null,
      })
      setResult(response)
    } catch (err) {
      setError(toErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  // ---- Onay bekliyor ekranı -------------------------------------------------
  if (result) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-10">
        <div className="w-full max-w-lg">
          <div className="card px-6 py-8 text-center">
            <div className="mx-auto grid size-14 place-items-center rounded-full bg-healthy-50">
              <CheckCircle2 className="size-8 text-healthy-600" aria-hidden="true" />
            </div>
            <h1 className="mt-4 text-lg font-semibold text-slate-900">
              Kaydınız alındı — onay bekliyor
            </h1>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">{result.message}</p>

            <dl className="mt-6 space-y-2 rounded-lg bg-slate-50 px-4 py-3 text-left text-sm">
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Kullanıcı adı</dt>
                <dd className="font-mono font-medium text-slate-900">{result.username}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Ad soyad</dt>
                <dd className="font-medium text-slate-900">{result.full_name}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Yerleşke</dt>
                <dd className="text-right font-medium text-slate-900">{result.site_name}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500">Talep edilen rol</dt>
                <dd className="font-medium text-slate-900">
                  {ROLE_CHOICES.find((r) => r.value === result.requested_role)?.label ??
                    result.requested_role}
                </dd>
              </div>
            </dl>

            <p className="mt-4 flex items-start gap-2 rounded-lg bg-caution-50 px-3 py-2 text-left text-xs leading-relaxed text-caution-800">
              <Info className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              Onay tamamlanana kadar giriş denemeleriniz reddedilecektir. Onaylandığında
              aynı kullanıcı adı ve şifreyle giriş yapabilirsiniz.
            </p>

            <button
              type="button"
              onClick={() =>
                navigate('/giris', {
                  replace: true,
                  state: { registered: result.message },
                })
              }
              className="btn-primary mt-6 w-full"
            >
              Giriş ekranına dön
            </button>
          </div>
        </div>
      </div>
    )
  }

  // ---- Kayıt formu ----------------------------------------------------------
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-10">
      <div className="w-full max-w-2xl">
        <Link
          to="/giris"
          className="mb-4 inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-700"
        >
          <ArrowLeft className="size-4" aria-hidden="true" />
          Giriş ekranına dön
        </Link>

        <div className="card px-6 py-6">
          <div className="flex items-start gap-3 border-b border-slate-200 pb-4">
            <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-brand-50">
              <UserPlus className="size-5 text-brand-700" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-base font-semibold text-slate-900">Yeni Kayıt</h1>
              <p className="mt-0.5 text-sm text-slate-500">
                Kaydınız, yetkili yönetici onayından sonra etkinleşir.
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5 pt-5">
            {/* --- Rol talebi --- */}
            <fieldset>
              <legend className="mb-2 text-sm font-medium text-slate-700">
                Hangi amaçla kullanacaksınız?
              </legend>
              <div className="grid gap-3 sm:grid-cols-2">
                {ROLE_CHOICES.map((choice) => {
                  const Icon = choice.icon
                  const active = requestedRole === choice.value
                  return (
                    <button
                      key={choice.value}
                      type="button"
                      onClick={() => setRequestedRole(choice.value)}
                      className={`cursor-pointer rounded-lg border px-4 py-3 text-left transition-colors ${
                        active
                          ? 'border-brand-500 bg-brand-50 ring-1 ring-brand-500'
                          : 'border-slate-200 bg-white hover:border-slate-300'
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <Icon
                          className={`size-4 ${active ? 'text-brand-700' : 'text-slate-400'}`}
                          aria-hidden="true"
                        />
                        <span className="text-sm font-medium text-slate-900">
                          {choice.label}
                        </span>
                      </span>
                      <span className="mt-1.5 block text-xs leading-relaxed text-slate-600">
                        {choice.description}
                      </span>
                      <span className="mt-1.5 block text-[11px] font-medium text-slate-400">
                        {choice.approver}
                      </span>
                    </button>
                  )
                })}
              </div>
            </fieldset>

            {/* --- Yerleşke --- */}
            <div>
              <label htmlFor="site" className="mb-1 block text-sm font-medium text-slate-700">
                Bağlı olduğunuz birim <span className="text-critical-500">*</span>
              </label>
              {sitesLoading ? (
                <div className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-500">
                  <Spinner /> Birimler yükleniyor…
                </div>
              ) : (
                <SiteSelectField id="site" sites={sites} value={siteId} onChange={setSiteId} />
              )}
              <p className="mt-1 text-xs text-slate-500">
                Talepleriniz yalnızca bu birim için geçerli olur ve bu birimin yöneticisine
                düşer.
              </p>
            </div>

            {/* --- Kimlik bilgileri --- */}
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="fullName"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Ad soyad <span className="text-critical-500">*</span>
                </label>
                <input
                  id="fullName"
                  required
                  minLength={3}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label htmlFor="title" className="mb-1 block text-sm font-medium text-slate-700">
                  Görev / unvan
                </label>
                <input
                  id="title"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Örn. Bakım Teknisyeni"
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label
                  htmlFor="regUsername"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Kullanıcı adı <span className="text-critical-500">*</span>
                </label>
                <input
                  id="regUsername"
                  required
                  minLength={3}
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label htmlFor="email" className="mb-1 block text-sm font-medium text-slate-700">
                  E-posta <span className="text-critical-500">*</span>
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
              <div>
                <label htmlFor="phone" className="mb-1 block text-sm font-medium text-slate-700">
                  Dahili / telefon
                </label>
                <input
                  id="phone"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
            </div>

            {/* --- Şifre --- */}
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="regPassword"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Şifre <span className="text-critical-500">*</span>
                </label>
                <input
                  id="regPassword"
                  type="password"
                  required
                  minLength={MIN_PASSWORD_LENGTH}
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
                <p className="mt-1 text-xs text-slate-500">
                  En az {MIN_PASSWORD_LENGTH} karakter.
                </p>
              </div>
              <div>
                <label
                  htmlFor="passwordRepeat"
                  className="mb-1 block text-sm font-medium text-slate-700"
                >
                  Şifre (tekrar) <span className="text-critical-500">*</span>
                </label>
                <input
                  id="passwordRepeat"
                  type="password"
                  required
                  autoComplete="new-password"
                  value={passwordRepeat}
                  onChange={(e) => setPasswordRepeat(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900"
                />
              </div>
            </div>

            {validationError && (
              <p className="text-sm text-critical-600">{validationError}</p>
            )}
            {error && <ErrorBanner message={error} />}

            <button type="submit" disabled={!canSubmit} className="btn-primary w-full">
              {submitting ? <Spinner /> : <UserPlus className="size-4" aria-hidden="true" />}
              {submitting ? 'Kayıt gönderiliyor…' : 'Kayıt talebi gönder'}
            </button>

            <p className="text-center text-xs leading-relaxed text-slate-400">
              Bu bir kavram kanıtı sistemidir. Gerçek dağıtımda kayıt, kurumsal dizin
              (LDAP/SSO) üzerinden yapılmalı ve şifre burada tutulmamalıdır.
            </p>
          </form>
        </div>
      </div>
    </div>
  )
}
