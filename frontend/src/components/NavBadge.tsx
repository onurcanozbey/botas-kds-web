/**
 * Navigasyon Bildirim Rozeti
 * ============================
 *
 * Menü öğesinin sağ üstüne oturan kırmızı sayaç — mesajlaşma uygulamalarının
 * uygulama simgesindeki rozetiyle aynı okuma alışkanlığına yaslanır.
 *
 * **Renk seçimi.** Kırmızı, panelde başka hiçbir yerde "gezinme" anlamında
 * kullanılmıyor; yalnızca kritik stok ve hayati kalem uyarılarında var. Bu
 * yüzden burada da "bekleyen iş" anlamıyla tutarlı okunuyor. Koyu lacivert
 * başlık üzerinde beyaz rakam ve ince beyaz halka (`ring`) ile ayrışıyor;
 * halka olmadan rozet, altındaki menü öğesiyle görsel olarak kaynaşıyordu.
 *
 * **Erişilebilirlik.** Rakam tek başına ekran okuyucuda "3" diye okunur ve
 * hiçbir şey ifade etmez; bu yüzden görsel rakam `aria-hidden` ve yanına
 * `sr-only` bir açıklama konuyor ("3 bekleyen iş"). Rozet ayrıca
 * `aria-live="polite"` ile sarılı değil — sayının kendiliğinden değişmesi
 * ekran okuyucuyu her yoklamada bölmemeli.
 *
 * Sıfır değerinde hiçbir şey çizilmez: "0" gösteren bir rozet, bakılması
 * gereken bir şey varmış izlenimi verir.
 */

/** Bundan büyük sayılar "99+" olarak kısaltılır; rozet dairesel kalsın. */
const MAX_DISPLAY = 99

interface NavBadgeProps {
  count: number
  /** Ekran okuyucuya ne bekliyor olduğunu söyler ("bekleyen talep" gibi). */
  label?: string
}

export function NavBadge({ count, label = 'bekleyen iş' }: NavBadgeProps) {
  if (count <= 0) return null

  const display = count > MAX_DISPLAY ? `${MAX_DISPLAY}+` : String(count)

  return (
    <span
      // `min-w` + `px` birlikte: tek haneli sayıda tam daire, çok haneli
      // sayıda hap biçimi. Sabit genişlik verilseydi "99+" taşardı.
      className="ml-1 inline-flex min-w-[1.15rem] items-center justify-center rounded-full bg-critical-500 px-1.5 py-0.5 text-[10px] leading-none font-semibold text-white ring-1 ring-white/40"
    >
      <span aria-hidden="true">{display}</span>
      <span className="sr-only">
        {count} {label}
      </span>
    </span>
  )
}
