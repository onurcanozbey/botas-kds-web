/**
 * BOTAŞ Amblemi
 * ==============
 *
 * Kurumun amblemini izleyen sade bir yeniden çizim: kırmızı kalkan çerçeve,
 * içinde tırtıklı bir çark ve çarkın ortasında beyaz "b" harfi.
 *
 * SVG olarak yazıldı, raster dosya olarak değil: her ölçekte keskin kalıyor,
 * rengini `currentColor` üzerinden temadan alabiliyor ve derleme çıktısına
 * ayrı bir varlık eklemiyor.
 *
 * `variant` iki kullanım içindir:
 *   * `solid`   — açık zeminde (giriş kartı): dolu kırmızı kalkan.
 *   * `inverse` — koyu zeminde (kenar çubuğu): beyaz konturlu kalkan.
 *
 * Not: bu bir yeniden yorumdur, kurumun tescilli amblem dosyası değildir.
 * Gerçek dağıtımda kurumsal kimlik biriminden alınan asıl dosya
 * kullanılmalıdır.
 */

/** Çarkın diş sayısı. Amblemdeki yoğunluğa yakın, ama okunur kalacak kadar az. */
const TOOTH_COUNT = 16

interface BotasLogoProps {
  className?: string
  variant?: 'solid' | 'inverse'
  /** Erişilebilir ad; süsleme olarak kullanılıyorsa boş bırakın. */
  title?: string
}

/** Tırtıklı çarkın dış hattını üretir: dış ve iç yarıçap arasında gidip gelir. */
function gearPath(cx: number, cy: number, outer: number, inner: number): string {
  const steps = TOOTH_COUNT * 2
  const points: string[] = []

  for (let i = 0; i < steps; i += 1) {
    const radius = i % 2 === 0 ? outer : inner
    // -90°'den başla ki ilk diş tam tepede olsun; amblem simetrik görünsün.
    const angle = (Math.PI * 2 * i) / steps - Math.PI / 2
    const x = cx + radius * Math.cos(angle)
    const y = cy + radius * Math.sin(angle)
    points.push(`${x.toFixed(2)},${y.toFixed(2)}`)
  }

  return `M${points.join('L')}Z`
}

export function BotasLogo({
  className = 'size-10',
  variant = 'solid',
  title = 'BOTAŞ',
}: BotasLogoProps) {
  const inverse = variant === 'inverse'
  const body = inverse ? 'none' : 'currentColor'
  const stroke = 'currentColor'

  return (
    <svg
      viewBox="0 0 64 72"
      className={className}
      role={title ? 'img' : 'presentation'}
      aria-label={title || undefined}
      aria-hidden={title ? undefined : true}
    >
      {title && <title>{title}</title>}

      {/* Kalkan: üstte omuzlar, altta yuvarlatılmış sivri uç. */}
      <path
        d="M32 2 C20 2 10 4 4 6 L4 38 C4 52 16 63 32 70 C48 63 60 52 60 38 L60 6 C54 4 44 2 32 2 Z"
        fill={body}
        stroke={stroke}
        strokeWidth={inverse ? 3 : 0}
        strokeLinejoin="round"
      />

      {/* İç beyaz alan — kalkanın içindeki zemin. */}
      <path
        d="M32 9 C22 9 14 10.5 9.5 12 L9.5 38 C9.5 49 19 58 32 64 C45 58 54.5 49 54.5 38 L54.5 12 C50 10.5 42 9 32 9 Z"
        fill={inverse ? 'none' : 'white'}
        stroke={inverse ? stroke : 'none'}
        strokeWidth={inverse ? 2 : 0}
        strokeLinejoin="round"
      />

      {/* Tırtıklı çark. */}
      <path d={gearPath(32, 33, 19, 15)} fill={inverse ? stroke : 'currentColor'} />

      {/* Çarkın göbeği — "b" harfinin oturduğu açık alan. */}
      <circle cx="32" cy="33" r="10.5" fill={inverse ? 'var(--color-brand-800, #7a1218)' : 'white'} />

      {/* "b" harfi: dikey sap + gövde halkası. */}
      <path
        d="M27.5 24.5 L27.5 40.5"
        stroke={inverse ? stroke : 'currentColor'}
        strokeWidth="3.2"
        strokeLinecap="round"
        fill="none"
      />
      <circle
        cx="33"
        cy="36"
        r="4.6"
        fill="none"
        stroke={inverse ? stroke : 'currentColor'}
        strokeWidth="3.2"
      />
    </svg>
  )
}
