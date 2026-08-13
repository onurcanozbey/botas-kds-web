/**
 * BOTAŞ Kurum İşareti
 * =====================
 *
 * Kurumun görsel kimliğinden esinlenen sade bir işaret: kırmızı yuvarlak
 * zemin üzerinde bir alev. Doğal gaz ve petrol taşımacılığı yapan kurumun
 * simgesi alevdir; yuvarlak zemin de bir mühür/rozet okuması verir.
 *
 * SVG olarak yazıldı, raster bir dosya olarak değil: her ölçekte keskin
 * kalıyor, tema rengini `currentColor` üzerinden alabiliyor ve derleme
 * çıktısına ayrı bir varlık eklemiyor.
 *
 * `variant` iki kullanım içindir:
 *   * `solid` — açık zeminde (giriş ekranı): dolu kırmızı daire, beyaz alev.
 *   * `inverse` — koyu zeminde (kenar çubuğu): beyaz halka, beyaz alev.
 */

interface BotasLogoProps {
  className?: string
  variant?: 'solid' | 'inverse'
  /** Erişilebilir ad; süsleme olarak kullanılıyorsa boş bırakın. */
  title?: string
}

export function BotasLogo({
  className = 'size-10',
  variant = 'solid',
  title = 'BOTAŞ',
}: BotasLogoProps) {
  const inverse = variant === 'inverse'

  return (
    <svg
      viewBox="0 0 48 48"
      className={className}
      role={title ? 'img' : 'presentation'}
      aria-label={title || undefined}
      aria-hidden={title ? undefined : true}
    >
      {title && <title>{title}</title>}

      <circle
        cx="24"
        cy="24"
        r="22"
        fill={inverse ? 'none' : 'currentColor'}
        stroke={inverse ? 'currentColor' : 'none'}
        strokeWidth={inverse ? 2.5 : 0}
      />

      {/* Alev: dıştaki gövde ve içteki çekirdek. İki parça, tek renkte
          düz bir siluetten daha okunur bir simge veriyor. */}
      <path
        d="M24 9c1.6 5.2 5.1 7.4 7.4 10.6 2.1 2.9 2.9 5.7 2.9 8.4 0 5.9-4.6 10-10.3 10s-10.3-4.1-10.3-10c0-3.6 1.6-6.6 3.8-9.1.6 1.5 1.6 2.6 2.8 3.2-.5-4.6 1.2-9.5 3.7-13.1z"
        fill={inverse ? 'currentColor' : 'white'}
      />
      <path
        d="M24 22c1.9 2.3 3.9 4 3.9 6.9 0 2.5-1.8 4.3-3.9 4.3s-3.9-1.8-3.9-4.3c0-1.7.8-3 1.9-4.2.2.7.6 1.2 1.1 1.5-.2-1.6.3-3.1.9-4.2z"
        fill={inverse ? 'var(--color-brand-700, #b3151d)' : 'currentColor'}
      />
    </svg>
  )
}
