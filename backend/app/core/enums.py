"""
Paylaşılan Alan Enumları
=========================

Hesaplama motorunun, kalıcılık katmanının ve API sözleşmesinin ortaklaşa
kullandığı sabit değer kümeleri.

Bu modül `core` altındadır ve HİÇBİR ŞEY import etmez (ne veritabanı ne web
çatısı). Bağımlılık yönü tek taraflıdır: `db` ve `api` katmanları buradan
okur, buraya yazmaz. Böylece hesaplama motorunun saflığı korunur.

Tüm enumlar `str` türevidir; bu sayede doğrudan JSON'a serileştirilebilir ve
SQLite'ta metin olarak saklanabilir.
"""

from __future__ import annotations

from enum import Enum


class Category(str, Enum):
    """Envanter kategorileri. Her kategori bir politika profiline eşlenir
    (bkz. core/policy_router.py)."""

    IT_DONANIM = "IT_Donanim"
    PC_PARCALARI = "PC_Parcalari"
    ELEKTRONIK = "Elektronik"
    GIDA = "Gida"
    MOBILYA = "Mobilya"
    PPE = "PPE"
    INSAAT_MALZEMELERI = "Insaat_Malzemeleri"


CATEGORY_LABELS: dict[str, str] = {
    Category.IT_DONANIM: "IT Donanımı",
    Category.PC_PARCALARI: "PC Parçaları",
    Category.ELEKTRONIK: "Elektronik",
    Category.GIDA: "Gıda",
    Category.MOBILYA: "Mobilya",
    Category.PPE: "Kişisel Koruyucu Ekipman",
    Category.INSAAT_MALZEMELERI: "İnşaat Malzemeleri",
}


class DemandModelType(str, Enum):
    """Beklenen talebin hangi motorla kestirileceği.

    WEIBULL_RELIABILITY : Filo yaş kohortlarından koşullu arıza olasılığı
                          (yedek parça talebi = arıza sayısı).
    TIME_SERIES_MA      : Geçmiş tüketim kayıtlarından hareketli ortalama.
    TIME_SERIES_WMA     : Ağırlıklı hareketli ortalama (yakın dönem ağırlıklı).
    """

    WEIBULL_RELIABILITY = "WEIBULL_RELIABILITY"
    TIME_SERIES_MA = "TIME_SERIES_MA"
    TIME_SERIES_WMA = "TIME_SERIES_WMA"


DEMAND_MODEL_LABELS: dict[str, str] = {
    DemandModelType.WEIBULL_RELIABILITY: "Weibull güvenilirlik",
    DemandModelType.TIME_SERIES_MA: "Hareketli ortalama",
    DemandModelType.TIME_SERIES_WMA: "Ağırlıklı hareketli ortalama",
}


class ReviewPolicy(str, Enum):
    """Stok gözden geçirme rejimi.

    CONTINUOUS : Q-sistemi. Stok sürekli izlenir, ROP'a düşünce sabit miktar
                 (Q*) sipariş edilir. Sipariş ZAMANI değişken, MİKTARI sabit.
    PERIODIC   : P-sistemi. Sabit takvimde (örn. her 30 günde bir) gözden
                 geçirilir ve stok hedef seviyeye (order-up-to-level)
                 tamamlanır. Sipariş zamanı sabit, miktarı değişken.
    """

    CONTINUOUS = "CONTINUOUS"
    PERIODIC = "PERIODIC"


REVIEW_POLICY_LABELS: dict[str, str] = {
    ReviewPolicy.CONTINUOUS: "Sürekli gözden geçirme (Q-sistemi)",
    ReviewPolicy.PERIODIC: "Periyodik gözden geçirme (P-sistemi)",
}


class InventoryPolicy(str, Enum):
    """Kategoriye atanan hesaplama motoru profili."""

    WEIBULL_EOQ = "WEIBULL_EOQ"          # IT donanımı, PC parçaları, elektronik
    NEWSVENDOR_FEFO = "NEWSVENDOR_FEFO"  # Gıda (bozulabilir, tek dönem)
    EOQ_PERIODIC = "EOQ_PERIODIC"        # Mobilya (klasik EOQ + P-sistemi)
    MINMAX_CRITICAL = "MINMAX_CRITICAL"  # PPE (Vital, yüksek servis seviyesi)
    MRP_LITE = "MRP_LITE"                # İnşaat (proje bazlı, patlamalı talep)


INVENTORY_POLICY_LABELS: dict[str, str] = {
    InventoryPolicy.WEIBULL_EOQ: "Weibull + EOQ",
    InventoryPolicy.NEWSVENDOR_FEFO: "Newsvendor + FEFO",
    InventoryPolicy.EOQ_PERIODIC: "EOQ + periyodik gözden geçirme",
    InventoryPolicy.MINMAX_CRITICAL: "Min-Max (kritik kalem)",
    InventoryPolicy.MRP_LITE: "Proje bazlı MRP",
}


class CriticalityClass(str, Enum):
    """VED sınıflandırması — kalemin operasyonel kritikliği.

    Parasal değerden BAĞIMSIZDIR: bir baret (PPE) düşük maliyetlidir ama
    yokluğu işi durdurur, dolayısıyla VITAL'dir. ABC sınıfı parasal değeri,
    VED sınıfı kritikliği ölçer; ikisi birlikte okunur.
    """

    VITAL = "VITAL"
    ESSENTIAL = "ESSENTIAL"
    DESIRABLE = "DESIRABLE"


CRITICALITY_LABELS: dict[str, str] = {
    CriticalityClass.VITAL: "Hayati",
    CriticalityClass.ESSENTIAL: "Gerekli",
    CriticalityClass.DESIRABLE: "Arzu edilir",
}


class AbcClass(str, Enum):
    """Yıllık kullanım değerine göre otomatik hesaplanan Pareto sınıfı."""

    A = "A"
    B = "B"
    C = "C"


class StockStatus(str, Enum):
    """Mevcut stokun yeniden sipariş noktasına göre durumu."""

    REORDER = "REORDER"    # stok <= ROP  -> sipariş tetiklenmeli
    WARNING = "WARNING"    # stok, ROP'un %25 üzerindeki dar bantta
    OK = "OK"              # stok yeterli
    UNKNOWN = "UNKNOWN"    # mevcut stok bilgisi verilmemiş


STOCK_STATUS_LABELS: dict[str, str] = {
    StockStatus.REORDER: "Sipariş tetiklenmeli",
    StockStatus.WARNING: "Sınırda",
    StockStatus.OK: "Stok yeterli",
    StockStatus.UNKNOWN: "Stok bilinmiyor",
}


class OrderStatus(str, Enum):
    """Sipariş durum makinesi.

    Geçerli geçişler (bkz. core/order_workflow.py):
        SUGGESTED -> PLACED -> RECEIVED
        SUGGESTED -> CANCELLED
        PLACED    -> CANCELLED
    RECEIVED uç durumdur; geri alınamaz.
    """

    SUGGESTED = "SUGGESTED"    # Önerildi (ROP tetiklendi)
    PLACED = "PLACED"          # Verildi (tedarikçiye iletildi)
    RECEIVED = "RECEIVED"      # Teslim Alındı (stoğa girdi)
    CANCELLED = "CANCELLED"    # İptal edildi


ORDER_STATUS_LABELS: dict[str, str] = {
    OrderStatus.SUGGESTED: "Önerildi",
    OrderStatus.PLACED: "Verildi",
    OrderStatus.RECEIVED: "Teslim Alındı",
    OrderStatus.CANCELLED: "İptal Edildi",
}

#: Kanban panosunda gösterilecek sütunlar (iptal edilenler ayrı listelenir).
ORDER_BOARD_COLUMNS: tuple[OrderStatus, ...] = (
    OrderStatus.SUGGESTED,
    OrderStatus.PLACED,
    OrderStatus.RECEIVED,
)


class UserRole(str, Enum):
    """Yetki rolleri. Kurumsal dizin (LDAP/SSO) bütünleşmesi kapsam dışıdır."""

    ADMIN = "ADMIN"      # kategori/parametre/veri değiştirebilir, sipariş yürütür
    VIEWER = "VIEWER"    # yalnızca okur


USER_ROLE_LABELS: dict[str, str] = {
    UserRole.ADMIN: "Yönetici",
    UserRole.VIEWER: "Görüntüleyici",
}


class RootCauseCategory(str, Enum):
    """Ishikawa (balık kılçığı) kök neden kategorileri.

    Stockout ve gecikme olayları bu beş başlıktan birine atanır; Pareto
    analizi bu dağılımdan üretilir.
    """

    INSAN = "INSAN"
    YONTEM = "YONTEM"
    MALZEME = "MALZEME"
    MAKINE = "MAKINE"
    OLCUM = "OLCUM"


ROOT_CAUSE_LABELS: dict[str, str] = {
    RootCauseCategory.INSAN: "İnsan",
    RootCauseCategory.YONTEM: "Yöntem",
    RootCauseCategory.MALZEME: "Malzeme",
    RootCauseCategory.MAKINE: "Makine",
    RootCauseCategory.OLCUM: "Ölçüm",
}


class EventType(str, Enum):
    """Kök neden kaydına konu olan olay tipi."""

    STOCKOUT = "STOCKOUT"          # stok tükendi
    DELAY = "DELAY"                # tedarik gecikti
    QUALITY = "QUALITY"            # gelen malzeme reddedildi
    EXPIRY = "EXPIRY"              # raf ömrü doldu (gıda vb.)


EVENT_TYPE_LABELS: dict[str, str] = {
    EventType.STOCKOUT: "Stoksuz kalma",
    EventType.DELAY: "Tedarik gecikmesi",
    EventType.QUALITY: "Kalite reddi",
    EventType.EXPIRY: "Raf ömrü aşımı",
}


def label_for(value: str, mapping: dict[str, str], fallback: str | None = None) -> str:
    """Enum değerini Türkçe etikete çevirir; bilinmeyen değerde makul bir
    yedek üretir (alt çizgileri boşluğa çevirerek)."""
    if value in mapping:
        return mapping[value]
    return fallback if fallback is not None else str(value).replace("_", " ")
