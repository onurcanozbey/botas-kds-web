/**
 * Paylaşılan Arayüz Parçaları
 * =============================
 *
 * Dashboard genelinde tekrar eden küçük yapılar (kart kabuğu, rozet, boş
 * durum, yükleniyor göstergesi). Tek yerde tutulmaları, panelin görsel
 * tutarlılığını korur.
 */

import type { ReactNode } from 'react'
import { AlertTriangle, Info, Loader2 } from 'lucide-react'
import type { StockStatus } from '../types'
import { STATUS_PRESENTATION } from '../lib/format'

// ---------------------------------------------------------------------------
// Kart
// ---------------------------------------------------------------------------

interface CardProps {
  title: string
  /** Başlığın hemen altında görünen kısa açıklama. */
  subtitle?: string
  /** Başlık satırının sağına yerleşen kontroller (seçim kutusu, buton...). */
  actions?: ReactNode
  children: ReactNode
  className?: string
}

export function Card({ title, subtitle, actions, children, className = '' }: CardProps) {
  return (
    <section className={`card ${className}`}>
      <header className="card-header">
        <div className="min-w-0">
          <h2 className="card-title">{title}</h2>
          {subtitle && <p className="mt-1 text-xs text-slate-500">{subtitle}</p>}
        </div>
        {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
      </header>
      <div className="p-5">{children}</div>
    </section>
  )
}

// ---------------------------------------------------------------------------
// Stok durumu rozeti
// ---------------------------------------------------------------------------

export function StatusBadge({ status }: { status: StockStatus }) {
  const presentation = STATUS_PRESENTATION[status]
  return (
    <span
      title={presentation.description}
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${presentation.badgeClass}`}
    >
      {presentation.label}
    </span>
  )
}

// ---------------------------------------------------------------------------
// Boş durum / yükleniyor / hata
// ---------------------------------------------------------------------------

export function EmptyState({
  icon,
  title,
  description,
}: {
  icon?: ReactNode
  title: string
  description?: string
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      {icon && <div className="text-slate-300">{icon}</div>}
      <p className="text-sm font-medium text-slate-600">{title}</p>
      {description && <p className="max-w-md text-xs text-slate-500">{description}</p>}
    </div>
  )
}

export function Spinner({ className = 'size-4' }: { className?: string }) {
  return <Loader2 className={`${className} animate-spin`} aria-hidden="true" />
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string
  onRetry?: () => void
}) {
  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-lg border border-critical-200 bg-critical-50 px-4 py-3"
    >
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-critical-600" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        <p className="text-sm text-critical-700">{message}</p>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary shrink-0 py-1 text-xs">
          Tekrar dene
        </button>
      )}
    </div>
  )
}

export function InfoBanner({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-brand-200 bg-brand-50 px-4 py-3">
      <Info className="mt-0.5 size-4 shrink-0 text-brand-600" aria-hidden="true" />
      <div className="min-w-0 flex-1 text-sm text-brand-800">{children}</div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Kaydırıcı (slider) - parametre paneli için
// ---------------------------------------------------------------------------

interface SliderFieldProps {
  label: string
  hint?: string
  value: number
  min: number
  max: number
  step: number
  /** Kaydırıcının sağında gösterilecek biçimlenmiş değer. */
  display: string
  onChange: (value: number) => void
  disabled?: boolean
}

export function SliderField({
  label,
  hint,
  value,
  min,
  max,
  step,
  display,
  onChange,
  disabled = false,
}: SliderFieldProps) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3">
        <label className="text-sm font-medium text-slate-700">{label}</label>
        <span className="tabular text-sm font-semibold text-brand-700">{display}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        disabled={disabled}
        onChange={(event) => onChange(Number(event.target.value))}
        className="mt-2 w-full cursor-pointer accent-brand-600 disabled:cursor-not-allowed disabled:opacity-50"
        aria-label={label}
      />
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  )
}
