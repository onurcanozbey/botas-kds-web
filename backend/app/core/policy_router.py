"""
Kategori Politika Yönlendiricisi
==================================

Envanter kalemlerinin hepsi aynı matematikle yönetilemez. Bir sunucu diski
ile bir kilo domates ya da bir baret arasındaki fark, parametre farkı değil
MODEL farkıdır:

* Disk **arızalanır** → talep bir güvenilirlik sürecidir (Weibull).
* Domates **bozulur** → tek dönemlik karar, elde kalan değersizleşir
  (Newsvendor + FEFO).
* Baret **tükenir** ve yokluğu işi durdurur → maliyet optimizasyonu ikincil,
  bulunabilirlik birincil (Min-Max, yüksek servis seviyesi).
* Boru segmanı **projeyle** gelir → talep tahmin edilmez, proje planından
  türetilir (MRP).
* Mobilya **yavaş devreder** → sürekli izlemeye değmez (P-sistemi).

Bu modül, kalemin `category` ve `demand_model_type` alanlarına bakarak hangi
motorun çalışacağına karar verir. Karar tablosu tek yerde toplandığı için
yeni bir kategori eklemek, `CATEGORY_POLICY` sözlüğüne bir satır eklemekten
ibarettir.

Modül saftır: veritabanı veya web çatısı import etmez.
"""

from __future__ import annotations

from dataclasses import dataclass

from .enums import Category, CriticalityClass, DemandModelType, InventoryPolicy, ReviewPolicy

#: Kategori → varsayılan politika motoru.
CATEGORY_POLICY: dict[str, InventoryPolicy] = {
    Category.IT_DONANIM.value: InventoryPolicy.WEIBULL_EOQ,
    Category.PC_PARCALARI.value: InventoryPolicy.WEIBULL_EOQ,
    Category.ELEKTRONIK.value: InventoryPolicy.WEIBULL_EOQ,
    Category.GIDA.value: InventoryPolicy.NEWSVENDOR_FEFO,
    Category.MOBILYA.value: InventoryPolicy.EOQ_PERIODIC,
    Category.PPE.value: InventoryPolicy.MINMAX_CRITICAL,
    Category.INSAAT_MALZEMELERI.value: InventoryPolicy.MRP_LITE,
}

#: Politikaların doğal gözden geçirme rejimi. Kategori parametresinde
#: açıkça bir tercih yoksa bu kullanılır.
POLICY_REVIEW_MODE: dict[InventoryPolicy, ReviewPolicy] = {
    InventoryPolicy.WEIBULL_EOQ: ReviewPolicy.CONTINUOUS,
    InventoryPolicy.NEWSVENDOR_FEFO: ReviewPolicy.PERIODIC,
    InventoryPolicy.EOQ_PERIODIC: ReviewPolicy.PERIODIC,
    InventoryPolicy.MINMAX_CRITICAL: ReviewPolicy.CONTINUOUS,
    InventoryPolicy.MRP_LITE: ReviewPolicy.PERIODIC,
}

#: Politikanın neden seçildiğini açıklayan kısa gerekçe. Arayüzde ipucu
#: olarak gösterilir; kullanıcı "bu kalem neden farklı hesaplanıyor?"
#: sorusunu sorduğunda cevabı yerinde bulur.
POLICY_RATIONALE: dict[InventoryPolicy, str] = {
    InventoryPolicy.WEIBULL_EOQ: (
        "Talep bir arıza sürecidir; cihaz yaşlandıkça yedek parça ihtiyacı "
        "değişir. Weibull güvenilirlik modeli koşullu arıza olasılığından "
        "talebi türetir, EOQ toplam maliyeti minimize eder."
    ),
    InventoryPolicy.NEWSVENDOR_FEFO: (
        "Bozulabilir kalem: elde kalan stok değersizleşir. Tek dönemlik "
        "Newsvendor kararı, stoksuz kalma ile atık maliyetini dengeler; "
        "çıkışlar son kullanma tarihine göre (FEFO) yapılır. Raf ömrü "
        "kısıtı, sık ve küçük sipariş politikasını gerektirir."
    ),
    InventoryPolicy.EOQ_PERIODIC: (
        "Yavaş devreden kalem: stoğu sürekli izlemenin idari maliyeti "
        "faydasından yüksek. Sabit takvimde gözden geçirilip hedef seviyeye "
        "tamamlanır (P-sistemi)."
    ),
    InventoryPolicy.MINMAX_CRITICAL: (
        "Kritik (VED: Hayati) kalem: birim maliyeti düşük olsa da yokluğu "
        "operasyonu durdurur. Maliyet optimizasyonu yerine bulunabilirlik "
        "önceliklidir; yüksek servis seviyesiyle Min-Max bandı uygulanır."
    ),
    InventoryPolicy.MRP_LITE: (
        "Proje bazlı, düzensiz (patlamalı) talep: ortalama tüketim hiçbir "
        "ayda gerçekleşmez. Talep tahmin edilmez, bilinen proje takviminden "
        "türetilir ve tedarik süresi kadar geriye kaydırılır."
    ),
}


def _parse_policy(value: str | None) -> InventoryPolicy | None:
    """Metin politika kodunu enum'a çevirir; tanınmayanı sessizce yok sayar.

    Sessiz yok sayma bilinçli: kategori kaydı elle veya eski bir sürümle
    bozulmuş olsa bile analiz çökmemeli, yerleşik varsayılana düşmelidir.
    """
    if not value:
        return None
    try:
        return InventoryPolicy(value)
    except ValueError:
        return None


@dataclass(frozen=True)
class PolicyDecision:
    """Bir kalem için hangi motorun, hangi rejimde çalışacağı."""

    policy: InventoryPolicy
    review_policy: ReviewPolicy
    demand_model_type: str
    rationale: str
    #: Kategori varsayılanı, kalemin kritikliği nedeniyle geçersiz kılındıysa.
    overridden_by_criticality: bool = False


def resolve_policy(
    category: str,
    demand_model_type: str | None = None,
    criticality_class: str | None = None,
    review_policy_override: str | None = None,
    policy_override: str | None = None,
) -> PolicyDecision:
    """Kalem için politika kararını üretir.

    Karar sırası:

    1. Kategorinin politikası belirlenir. `policy_override` verilmişse o
       kullanılır — kategoriler artık veritabanından yönetilebildiği için
       politikayı çağıran katman taşır. Verilmezse yerleşik `CATEGORY_POLICY`
       tablosuna, o da tanımıyorsa EOQ tabanlı varsayılana düşülür.
    2. Kalem **Hayati (VITAL)** ise ve kategorisi doğal olarak maliyet
       optimizasyonu yapıyorsa (EOQ tabanlı), politika Min-Max'a yükseltilir.
       Gerekçe: hayati bir kalemde stoksuz kalmanın bedeli, fazladan stok
       tutmanın bedeliyle kıyaslanamaz. Bozulabilir (Newsvendor) ve proje
       bazlı (MRP) kalemlerde bu yükseltme YAPILMAZ — orada kısıt maliyet
       değil, raf ömrü veya proje takvimidir.
    3. Kategori parametresinde açık bir gözden geçirme rejimi varsa o
       kullanılır; yoksa politikanın doğal rejimi.

    Bilinmeyen kategorilerde EOQ tabanlı varsayılana düşülür; bu, yeni bir
    kategori eklendiğinde sistemin çökmesini değil makul bir davranış
    sergilemesini sağlar.

    `policy_override` parametresi bu modülü SAF tutmak için var: kategori
    tanımları veritabanına taşındı ama bu modül veritabanı tanımaz. Kaydı
    okuyan katman politikayı buraya veri olarak geçirir.
    """
    policy = _parse_policy(policy_override) or CATEGORY_POLICY.get(
        category, InventoryPolicy.WEIBULL_EOQ
    )
    overridden = False

    if criticality_class == CriticalityClass.VITAL.value and policy in (
        InventoryPolicy.WEIBULL_EOQ,
        InventoryPolicy.EOQ_PERIODIC,
    ):
        policy = InventoryPolicy.MINMAX_CRITICAL
        overridden = True

    if review_policy_override in (ReviewPolicy.CONTINUOUS.value, ReviewPolicy.PERIODIC.value):
        review = ReviewPolicy(review_policy_override)
    else:
        review = POLICY_REVIEW_MODE[policy]

    resolved_demand_model = demand_model_type or default_demand_model(category)

    return PolicyDecision(
        policy=policy,
        review_policy=review,
        demand_model_type=resolved_demand_model,
        rationale=POLICY_RATIONALE[policy],
        overridden_by_criticality=overridden,
    )


def default_demand_model(category: str) -> str:
    """Kategori için varsayılan talep modeli.

    Arıza tabanlı kategoriler Weibull, düzensiz talepli inşaat ağırlıklı
    hareketli ortalama, diğerleri düz hareketli ortalama kullanır.
    """
    policy = CATEGORY_POLICY.get(category, InventoryPolicy.WEIBULL_EOQ)
    if policy is InventoryPolicy.WEIBULL_EOQ:
        return DemandModelType.WEIBULL_RELIABILITY.value
    if policy is InventoryPolicy.MRP_LITE:
        return DemandModelType.TIME_SERIES_WMA.value
    if category == Category.GIDA.value:
        return DemandModelType.TIME_SERIES_WMA.value
    return DemandModelType.TIME_SERIES_MA.value


def requires_fleet_data(decision: PolicyDecision) -> bool:
    """Bu politika sahadaki cihaz yaş kohortlarına ihtiyaç duyar mı?"""
    return decision.demand_model_type == DemandModelType.WEIBULL_RELIABILITY.value


def requires_demand_history(decision: PolicyDecision) -> bool:
    """Bu politika geçmiş tüketim kayıtlarına ihtiyaç duyar mı?"""
    return not requires_fleet_data(decision)


def supported_categories() -> list[str]:
    return list(CATEGORY_POLICY)
