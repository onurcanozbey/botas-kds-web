/**
 * BOTAŞ Amblemi
 * ==============
 *
 * Kurumun asıl amblemi (`staj/botas-logo.png`). Önceki sürümde amblem SVG
 * olarak yeniden çizilmişti; kurumsal kimlikte yaklaşık bir çizim yerine
 * dosyanın kendisi kullanılmalı, o yüzden çizim kaldırıldı.
 *
 * Kaynak dosya amblemin altında "BOTAŞ" yazısını da taşıyor. Buradaki varlık
 * yalnızca amblem kısmı: arayüzde logo 28–56px arasında bir kare rozetin
 * içinde duruyor, yazı bu ölçekte okunmuyor ve kurum adı zaten rozetin
 * yanında metin olarak yazılı.
 *
 * Amblem tek renk (kırmızı) olduğundan yalnızca açık zeminde okunur. Koyu
 * zeminde kullanılacaksa çağıran taraf beyaz bir rozetin içine koymalı —
 * kenar çubuğu ve giriş kartı bunu yapıyor.
 */

import amblem from '../assets/botas-amblem.png'

interface BotasLogoProps {
  className?: string
  /** Erişilebilir ad; süsleme olarak kullanılıyorsa boş bırakın. */
  title?: string
}

export function BotasLogo({ className = 'size-10', title = 'BOTAŞ' }: BotasLogoProps) {
  return (
    <img
      src={amblem}
      // Kare tuvale ortalanmış olarak kaydedildi; `object-contain` en-boy
      // oranını her kutu ölçüsünde koruyor.
      className={`${className} object-contain`}
      alt={title}
      aria-hidden={title ? undefined : true}
      draggable={false}
    />
  )
}
