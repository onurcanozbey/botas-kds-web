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

#: Kanban panosunda gösterilecek sütunlar — yalnızca ELDE EYLEM bekleyen
#: siparişler. TESLİM ALINDI ve İPTAL EDİLDİ uç durumlardır; pano üzerinde
#: kalıcı olarak birikip listeyi büyütmemeleri için buraya alınmazlar.
#: Kapanmış siparişler `GET /api/orders?status=RECEIVED&status=CANCELLED`
#: ile "Sipariş Geçmişi" sayfasından görülür.
ORDER_BOARD_COLUMNS: tuple[OrderStatus, ...] = (
    OrderStatus.SUGGESTED,
    OrderStatus.PLACED,
)

#: Uç (kapanmış) durumlar — panodan çıkıp geçmişe düşerler.
CLOSED_ORDER_STATUSES: tuple[OrderStatus, ...] = (
    OrderStatus.RECEIVED,
    OrderStatus.CANCELLED,
)


class SiteType(str, Enum):
    """Organizasyon birimi türü.

    BOTAŞ örgüt yapısı hiyerarşiktir: terminaller bağlı oldukları bölge
    müdürlüğü altında, ofisler bağlı oldukları iştirak altında yer alır.
    Tür bilgisi hem hiyerarşinin gösterimi hem de hangi malzeme
    kategorilerinin o birimde bulunacağı için kullanılır (bir genel
    müdürlükte kaynak elektrodu, bir terminalde ofis mobilyası aranmaz).
    """

    GENEL_MUDURLUK = "GENEL_MUDURLUK"
    DAIRE_BASKANLIGI = "DAIRE_BASKANLIGI"
    BOLGE_MUDURLUGU = "BOLGE_MUDURLUGU"
    ISLETME_MUDURLUGU = "ISLETME_MUDURLUGU"
    TERMINAL = "TERMINAL"
    #: Sermayesinin çoğunluğu BOTAŞ'a ait şirket (ör. BOTAŞ International).
    BAGLI_ORTAKLIK = "BAGLI_ORTAKLIK"
    #: BOTAŞ'ın pay sahibi olduğu şirket (ör. TPIC).
    ISTIRAK = "ISTIRAK"
    #: Bir bağlı ortaklık/iştirakin şehir ofisi.
    OFIS = "OFIS"
    #: Belirli bir projeye bağlı, süreli birim (ör. TANAP Kamulaştırma).
    PROJE_BIRIMI = "PROJE_BIRIMI"


SITE_TYPE_LABELS: dict[str, str] = {
    SiteType.GENEL_MUDURLUK: "Genel Müdürlük",
    SiteType.DAIRE_BASKANLIGI: "Daire Başkanlığı",
    SiteType.BOLGE_MUDURLUGU: "Bölge Müdürlüğü",
    SiteType.ISLETME_MUDURLUGU: "İşletme Müdürlüğü",
    SiteType.TERMINAL: "Terminal",
    SiteType.BAGLI_ORTAKLIK: "Bağlı Ortaklık",
    SiteType.ISTIRAK: "İştirak",
    SiteType.OFIS: "Ofis",
    SiteType.PROJE_BIRIMI: "Proje Birimi",
}


class OrgGroup(str, Enum):
    """Kurum şemasındaki üst düzey gruplama.

    Birimler arayüzde ve raporda bu üç başlık altında toplanır. Grup, birim
    TÜRÜNDEN TÜRETİLİR; ayrı bir sütun olarak saklanmaz. Aksi halde bir
    birim "İşletme Müdürlüğü" tipinde olup yanlışlıkla "Bağlı Ortaklıklar"
    grubuna yazılabilir ve iki alan birbiriyle çelişirdi.
    """

    MERKEZ = "MERKEZ"
    SAHA = "SAHA"
    ORTAKLIK = "ORTAKLIK"


ORG_GROUP_LABELS: dict[str, str] = {
    OrgGroup.MERKEZ: "Genel Müdürlük ve Merkez Birimler",
    OrgGroup.SAHA: "Bölge ve İşletme Müdürlükleri",
    OrgGroup.ORTAKLIK: "Bağlı Ortaklıklar, İştirakler ve Proje Birimleri",
}

#: Birim türü → üst düzey grup. Tek yönlü ve tam: her tür bir gruba düşer.
SITE_TYPE_GROUP: dict[str, str] = {
    SiteType.GENEL_MUDURLUK.value: OrgGroup.MERKEZ.value,
    SiteType.DAIRE_BASKANLIGI.value: OrgGroup.MERKEZ.value,
    SiteType.BOLGE_MUDURLUGU.value: OrgGroup.SAHA.value,
    SiteType.ISLETME_MUDURLUGU.value: OrgGroup.SAHA.value,
    SiteType.TERMINAL.value: OrgGroup.SAHA.value,
    SiteType.BAGLI_ORTAKLIK.value: OrgGroup.ORTAKLIK.value,
    SiteType.ISTIRAK.value: OrgGroup.ORTAKLIK.value,
    SiteType.OFIS.value: OrgGroup.ORTAKLIK.value,
    SiteType.PROJE_BIRIMI.value: OrgGroup.ORTAKLIK.value,
}

#: Grupların gösterim sırası — kurum şemasındaki sırayla aynı.
ORG_GROUP_ORDER: tuple[str, ...] = (
    OrgGroup.MERKEZ.value,
    OrgGroup.SAHA.value,
    OrgGroup.ORTAKLIK.value,
)


def group_for_site_type(site_type: str) -> str:
    """Birim türünün ait olduğu üst düzey grup.

    Tanınmayan tür saha grubuna düşer: yeni bir tür eklenip bu tabloya
    yazılmayı unutursa birim listeden kaybolmasın, en olası yerde görünsün.
    """
    return SITE_TYPE_GROUP.get(site_type, OrgGroup.SAHA.value)


class UserRole(str, Enum):
    """Yetki rolleri. Kurumsal dizin (LDAP/SSO) bütünleşmesi kapsam dışıdır.

    Kapsam kuralı: SUPER_ADMIN dışındaki her rol KENDİ YERLEŞKESİYLE
    sınırlıdır. Bu kısıt arayüzde değil, API bağımlılıklarında uygulanır
    (bkz. api/deps.py) — arayüzde gizlemek güvenlik önlemi değildir.
    """

    SUPER_ADMIN = "SUPER_ADMIN"  # tüm yerleşkeler; katalog ve parametre yönetimi
    SITE_ADMIN = "SITE_ADMIN"    # yalnızca kendi yerleşkesi; talepleri karşılar
    USER = "USER"                # yalnızca kendi yerleşkesi; talep oluşturur
    VIEWER = "VIEWER"            # salt okuma (raporlama/denetim)

    #: Eski tek-rollü sürümle uyumluluk için: ADMIN artık SUPER_ADMIN demektir.
    ADMIN = "SUPER_ADMIN"


USER_ROLE_LABELS: dict[str, str] = {
    UserRole.SUPER_ADMIN: "Sistem Yöneticisi",
    UserRole.SITE_ADMIN: "Yerleşke Yöneticisi",
    UserRole.USER: "Kullanıcı",
    UserRole.VIEWER: "Görüntüleyici",
}

#: Kendi yerleşkesi dışına çıkamayan roller.
SITE_SCOPED_ROLES: frozenset[str] = frozenset(
    {UserRole.SITE_ADMIN.value, UserRole.USER.value}
)

#: Yönetim işlemi yapabilen roller (talep karşılama, sipariş yürütme).
ADMIN_ROLES: frozenset[str] = frozenset(
    {UserRole.SUPER_ADMIN.value, UserRole.SITE_ADMIN.value}
)


class UserStatus(str, Enum):
    """Kayıt onay durumu.

    Kendi kaydını oluşturan kullanıcı doğrudan erişim ALMAZ; yetkili biri
    onaylayana kadar bekler. Aksi halde herhangi biri kendini yerleşke
    yöneticisi olarak kaydedip sipariş yürütebilirdi.
    """

    PENDING = "PENDING"      # onay bekliyor, giriş yapamaz
    ACTIVE = "ACTIVE"        # onaylandı
    REJECTED = "REJECTED"    # reddedildi
    SUSPENDED = "SUSPENDED"  # sonradan askıya alındı


USER_STATUS_LABELS: dict[str, str] = {
    UserStatus.PENDING: "Onay bekliyor",
    UserStatus.ACTIVE: "Aktif",
    UserStatus.REJECTED: "Reddedildi",
    UserStatus.SUSPENDED: "Askıya alındı",
}


class TicketType(str, Enum):
    """Kullanıcının açtığı talebin türü."""

    STOCK_SHORTAGE = "STOCK_SHORTAGE"  # stok azaldı / tükendi
    NEW_REQUEST = "NEW_REQUEST"        # yeni malzeme ihtiyacı
    FAULT_REPORT = "FAULT_REPORT"      # arıza bildirimi (yedek parça gerekebilir)
    QUALITY_ISSUE = "QUALITY_ISSUE"    # gelen malzemede sorun


TICKET_TYPE_LABELS: dict[str, str] = {
    TicketType.STOCK_SHORTAGE: "Stok azaldı",
    TicketType.NEW_REQUEST: "Yeni malzeme ihtiyacı",
    TicketType.FAULT_REPORT: "Arıza bildirimi",
    TicketType.QUALITY_ISSUE: "Malzeme kalite sorunu",
}


class TicketUrgency(str, Enum):
    """Talebin aciliyeti. Kuyruk sıralamasını belirler."""

    LOW = "LOW"
    NORMAL = "NORMAL"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


TICKET_URGENCY_LABELS: dict[str, str] = {
    TicketUrgency.LOW: "Düşük",
    TicketUrgency.NORMAL: "Normal",
    TicketUrgency.HIGH: "Yüksek",
    TicketUrgency.CRITICAL: "Kritik — iş durdu",
}

#: Kuyruk sıralaması için sayısal ağırlık (küçük = önce).
TICKET_URGENCY_ORDER: dict[str, int] = {
    TicketUrgency.CRITICAL: 0,
    TicketUrgency.HIGH: 1,
    TicketUrgency.NORMAL: 2,
    TicketUrgency.LOW: 3,
}


class TicketStatus(str, Enum):
    """Talep yaşam döngüsü.

        AÇIK ──▶ İNCELEMEDE ──┬──▶ SİPARİŞ VERİLDİ ──▶ KAPANDI
                              ├──▶ ÇÖZÜLDÜ (stok mevcut) ──▶ KAPANDI
                              └──▶ REDDEDİLDİ

    Yöneticinin iki yanıt yolu vardır: ya talepten bir sipariş üretir
    (ORDERED), ya da sipariş gerektirmediğini açıklayarak kapatır
    (RESOLVED / REJECTED).
    """

    OPEN = "OPEN"              # kullanıcı açtı, henüz görülmedi
    IN_REVIEW = "IN_REVIEW"    # yönetici inceliyor
    ORDERED = "ORDERED"        # sipariş oluşturuldu
    RESOLVED = "RESOLVED"      # sipariş gerekmedi (stok mevcut vb.)
    REJECTED = "REJECTED"      # talep uygun bulunmadı
    CLOSED = "CLOSED"          # kullanıcı da onayladı, kapandı


TICKET_STATUS_LABELS: dict[str, str] = {
    TicketStatus.OPEN: "Açık",
    TicketStatus.IN_REVIEW: "İncelemede",
    TicketStatus.ORDERED: "Sipariş verildi",
    TicketStatus.RESOLVED: "Çözüldü",
    TicketStatus.REJECTED: "Reddedildi",
    TicketStatus.CLOSED: "Kapandı",
}

#: Henüz sonuçlanmamış talepler — yönetici kuyruğunda görünür.
OPEN_TICKET_STATUSES: frozenset[str] = frozenset(
    {TicketStatus.OPEN.value, TicketStatus.IN_REVIEW.value}
)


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
