"""
ABC (Pareto) ve VED Sınıflandırması
=====================================

**ABC** kalemleri PARASAL önemine göre ayırır. Yıllık kullanım değeri
(yıllık talep × birim maliyet) büyükten küçüğe sıralanır, kümülatif payı
alınır ve eşiklere göre sınıflandırılır:

    A : kümülatif değerin ilk %80'i     → sıkı takip, sık gözden geçirme
    B : sonraki %15                     → orta düzey kontrol
    C : son %5                          → gevşek kontrol, toplu sipariş

Az sayıda kalem toplam değerin çoğunu oluşturur (Pareto ilkesi); yönetim
dikkatinin nereye yoğunlaşacağını bu belirler.

**VED** ise KRİTİKLİĞE göre ayırır ve parasal değerden bağımsızdır:

    Vital     : yokluğu operasyonu durdurur
    Essential : yokluğu verimi düşürür ama durdurmaz
    Desirable : konfor/iyileştirme kalemi

İkisinin birlikte okunması şart. Bir baret C sınıfıdır (ucuz) ama Vital'dir
— stoksuz kalınamaz. Yalnızca ABC'ye bakan bir politika bu kalemi ihmal
eder ve iş güvenliği riski doğurur. Bu yüzden `combined_priority()`
fonksiyonu iki ekseni tek bir eylem önceliğine indirger.

Modül saftır: veritabanı veya web çatısı import etmez.
"""

from __future__ import annotations

from dataclasses import dataclass

from .enums import AbcClass, CriticalityClass

#: Kümülatif değer eşikleri. A sınıfı ilk %80, B %95'e kadar, gerisi C.
DEFAULT_A_THRESHOLD = 0.80
DEFAULT_B_THRESHOLD = 0.95


@dataclass(frozen=True)
class AbcResult:
    """Tek bir kalem için ABC hesabının çıktısı."""

    code: str
    annual_usage_value: float
    #: Toplam yıllık kullanım değeri içindeki payı (0-1).
    value_share: float
    #: Sıralamada bu kaleme kadar biriken pay (0-1).
    cumulative_share: float
    abc_class: str
    rank: int


def classify_abc(
    items: list[dict],
    *,
    code_key: str = "code",
    demand_key: str = "annual_demand",
    unit_cost_key: str = "unit_cost",
    a_threshold: float = DEFAULT_A_THRESHOLD,
    b_threshold: float = DEFAULT_B_THRESHOLD,
) -> list[AbcResult]:
    """Kalemleri yıllık kullanım değerine göre A/B/C sınıflarına ayırır.

    Sınıflandırma, kalemin kümülatif payı eşiği AŞTIĞI noktada değil, eşiği
    aşmadan ÖNCEKİ konumuna göre yapılır. Yani eşiği aşmaya sebep olan kalem
    hâlâ o sınıfa dahildir. Aksi halde tek bir baskın kalem (kümülatif payı
    tek başına %80'i geçen) hiç A sınıfı üretmezdi.

    Parameters
    ----------
    items : her biri kod, yıllık talep ve birim maliyet içeren sözlükler
    a_threshold, b_threshold : kümülatif pay eşikleri (0-1)

    Returns
    -------
    Yıllık kullanım değerine göre AZALAN sırada sonuçlar.
    """
    if not (0 < a_threshold < b_threshold < 1):
        raise ValueError(
            "Eşikler 0 < A < B < 1 koşulunu sağlamalıdır "
            f"(verilen: A={a_threshold}, B={b_threshold})."
        )
    if not items:
        return []

    scored = [
        {
            "code": str(item[code_key]),
            "value": max(0.0, float(item.get(demand_key, 0.0)))
            * max(0.0, float(item.get(unit_cost_key, 0.0))),
        }
        for item in items
    ]
    scored.sort(key=lambda row: row["value"], reverse=True)

    total = sum(row["value"] for row in scored)
    if total <= 0:
        # Hiçbir kalemin kullanım değeri yoksa ayrım anlamsız; hepsi C.
        return [
            AbcResult(
                code=row["code"],
                annual_usage_value=0.0,
                value_share=0.0,
                cumulative_share=0.0,
                abc_class=AbcClass.C.value,
                rank=index + 1,
            )
            for index, row in enumerate(scored)
        ]

    results: list[AbcResult] = []
    cumulative = 0.0

    for index, row in enumerate(scored):
        share = row["value"] / total
        # Sınıf, bu kalem EKLENMEDEN önceki kümülatif paya bakılarak seçilir.
        if cumulative < a_threshold:
            abc = AbcClass.A.value
        elif cumulative < b_threshold:
            abc = AbcClass.B.value
        else:
            abc = AbcClass.C.value

        cumulative += share
        results.append(
            AbcResult(
                code=row["code"],
                annual_usage_value=round(row["value"], 2),
                value_share=round(share, 6),
                cumulative_share=round(min(cumulative, 1.0), 6),
                abc_class=abc,
                rank=index + 1,
            )
        )

    return results


#: ABC × VED matrisinden türeyen eylem önceliği.
#: 1 = en yüksek öncelik (sıkı kontrol), 3 = en düşük.
_PRIORITY_MATRIX: dict[tuple[str, str], int] = {
    (AbcClass.A.value, CriticalityClass.VITAL.value): 1,
    (AbcClass.A.value, CriticalityClass.ESSENTIAL.value): 1,
    (AbcClass.A.value, CriticalityClass.DESIRABLE.value): 2,
    (AbcClass.B.value, CriticalityClass.VITAL.value): 1,
    (AbcClass.B.value, CriticalityClass.ESSENTIAL.value): 2,
    (AbcClass.B.value, CriticalityClass.DESIRABLE.value): 3,
    # Ucuz ama hayati kalemler (PPE) burada yakalanır: C sınıfı olmalarına
    # rağmen en yüksek önceliğe çıkarlar.
    (AbcClass.C.value, CriticalityClass.VITAL.value): 1,
    (AbcClass.C.value, CriticalityClass.ESSENTIAL.value): 3,
    (AbcClass.C.value, CriticalityClass.DESIRABLE.value): 3,
}

PRIORITY_LABELS: dict[int, str] = {
    1: "Sıkı kontrol",
    2: "Orta düzey kontrol",
    3: "Gevşek kontrol",
}


def combined_priority(abc_class: str, criticality_class: str) -> int:
    """ABC ve VED sınıflarını tek bir eylem önceliğine indirger (1 en yüksek).

    Bilinmeyen sınıf kombinasyonlarında en yüksek önceliğe (1) düşülür:
    sınıflandırma eksikse kalemi ihmal etmek, gereksiz yere izlemekten daha
    risklidir.
    """
    return _PRIORITY_MATRIX.get((abc_class, criticality_class), 1)


def pareto_curve(results: list[AbcResult]) -> list[dict[str, float]]:
    """Frontend'in çizeceği ABC Pareto eğrisi noktaları.

    Grafik sunucuda çizilmez; yalnızca sayısal seri döndürülür.
    """
    return [
        {
            "rank": result.rank,
            "code": result.code,
            "annual_usage_value": result.annual_usage_value,
            "cumulative_share": result.cumulative_share,
            "abc_class": result.abc_class,
        }
        for result in results
    ]


def class_distribution(results: list[AbcResult]) -> dict[str, dict[str, float]]:
    """A/B/C sınıflarının kalem sayısı ve değer payı dağılımı.

    "Kalemlerin %10'u değerin %80'ini oluşturuyor" tespitini üretir; Genel
    Özet sayfasındaki ABC dağılımı kartı bunu kullanır.
    """
    total_value = sum(r.annual_usage_value for r in results) or 1.0
    total_count = len(results) or 1

    distribution: dict[str, dict[str, float]] = {}
    for abc in (AbcClass.A.value, AbcClass.B.value, AbcClass.C.value):
        members = [r for r in results if r.abc_class == abc]
        distribution[abc] = {
            "item_count": len(members),
            "item_share": round(len(members) / total_count, 4),
            "value": round(sum(r.annual_usage_value for r in members), 2),
            "value_share": round(sum(r.annual_usage_value for r in members) / total_value, 4),
        }
    return distribution
