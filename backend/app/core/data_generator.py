"""
Sentetik (Mock) Veri Üretici
=============================

BOTAŞ KVKK ve bilgi güvenliği politikaları gereği bu PoC'de gerçek arıza
veya envanter verisi KULLANILMAMAKTADIR. Bu modül, literatürdeki tipik
güvenilirlik davranışlarından esinlenerek (örn. sabit disklerin "aşınma"
tipi artan arıza hızı, ağ anahtarlarının daha uzun ömürlü olması vb.)
rastgele/sentetik veri üretir. Buradaki Weibull parametreleri GERÇEK
BOTAŞ ekipman verisini YANSITMAZ.

İki veri seti üretir:
    1. failure_history  -> Geçmiş arıza kayıtları (time-to-failure, ay).
                            Aşama 1'de Weibull parametrelerini kestirmek için.
    2. fleet_inventory  -> Sahada/depoda aktif cihazların yaş dağılımı +
                            maliyet parametreleri. Aşama 1'de dinamik talep,
                            Aşama 2'de EOQ girdisi için.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

# Donanım türlerine göre "varsayımsal / literatüre esinlenilmiş" Weibull
# parametreleri (shape=k, scale=lambda [ay]). GERÇEK VERİ DEĞİLDİR.
HARDWARE_PROFILES: dict[str, dict] = {
    "Ag_Anahtari_Switch": {  # ağ anahtarları: nispeten uzun ömürlü, aşınma tipi
        "display_name": "Ağ Anahtarı (Switch)",
        "shape": 2.3, "scale": 96,
        "unit_cost": 45000, "holding_cost_rate": 0.18, "order_cost": 3500,
        "lead_time_days": 30,
    },
    "Sunucu_HDD": {  # sunucu sabit diskleri: klasik aşınma (wear-out) eğrisi
        "display_name": "Sunucu HDD",
        "shape": 2.0, "scale": 42,
        "unit_cost": 6500, "holding_cost_rate": 0.22, "order_cost": 1200,
        "lead_time_days": 21,
    },
    "Sunucu_SSD": {  # SSD: daha uzun ömür, orta şekil parametresi
        "display_name": "Sunucu SSD",
        "shape": 1.8, "scale": 60,
        "unit_cost": 9500, "holding_cost_rate": 0.20, "order_cost": 1200,
        "lead_time_days": 21,
    },
    "RAM_Modulu": {  # RAM: nispeten rastgele (elektronik) arıza
        "display_name": "RAM Modülü",
        "shape": 1.3, "scale": 72,
        "unit_cost": 2800, "holding_cost_rate": 0.15, "order_cost": 800,
        "lead_time_days": 14,
    },
    "Ofis_PC_PSU": {  # güç kaynağı üniteleri: erken arızalar da olabilir
        "display_name": "Ofis PC – Güç Kaynağı",
        "shape": 1.5, "scale": 54,
        "unit_cost": 1800, "holding_cost_rate": 0.15, "order_cost": 600,
        "lead_time_days": 10,
    },
    "UPS_Batarya": {  # UPS bataryaları: hızlı aşınma, kısa ömür
        "display_name": "UPS Bataryası",
        "shape": 2.6, "scale": 30,
        "unit_cost": 4200, "holding_cost_rate": 0.25, "order_cost": 1000,
        "lead_time_days": 25,
    },
}

# Filo yaş dağılımını çok modlu yapan satın alma dalgaları (ay cinsinden
# merkez yaş ve o dalganın toplam filo içindeki payı).
PURCHASE_WAVES: list[tuple[int, float]] = [(6, 0.45), (24, 0.35), (48, 0.20)]


def display_name(hardware_type: str) -> str:
    """Teknik anahtarı okunabilir Türkçe etikete çevirir.

    Bilinmeyen (kullanıcının kendi yüklediği) türler için alt çizgiler
    boşluğa çevrilerek makul bir etiket üretilir.
    """
    profile = HARDWARE_PROFILES.get(hardware_type)
    if profile:
        return profile["display_name"]
    return hardware_type.replace("_", " ")


def generate_failure_history(
    n_samples_per_type: int = 250,
    hardware_types: list[str] | None = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Her donanım türü için sentetik "time-to-failure" (ay) örneklemi üretir.

    Bu veri, gerçek sistemde saha/bakım kayıtlarından (CMMS, bilet sistemi
    vb.) elde edilecek geçmiş arıza sürelerinin yerini tutar.
    """
    rng = np.random.default_rng(seed)
    hardware_types = hardware_types or list(HARDWARE_PROFILES.keys())

    rows = []
    for hw in hardware_types:
        profile = HARDWARE_PROFILES[hw]
        samples = rng.weibull(profile["shape"], size=n_samples_per_type) * profile["scale"]
        rows.extend(
            {"hardware_type": hw, "time_to_failure_months": round(float(s), 2)}
            for s in samples
        )
    return pd.DataFrame(rows)


def generate_fleet_inventory(
    hardware_types: list[str] | None = None,
    seed: int = 7,
) -> pd.DataFrame:
    """Sahadaki cihazların yaş kohortlarını ve maliyet parametrelerini üretir.

    Gerçekçilik için her donanım türünde üç "satın alma dalgası" simüle
    edilir (farklı yıllarda yapılan toplu alımlar); bu da filoda çok modlu
    bir yaş dağılımına yol açar — gerçek kurumsal envanterlerin tipik yapısı.
    """
    rng = np.random.default_rng(seed)
    hardware_types = hardware_types or list(HARDWARE_PROFILES.keys())

    rows = []
    for hw in hardware_types:
        profile = HARDWARE_PROFILES[hw]
        total_units = int(rng.integers(80, 220))

        ages: list[float] = []
        for center, weight in PURCHASE_WAVES:
            n_wave = max(1, int(round(total_units * weight)))
            wave_ages = rng.normal(loc=center, scale=max(2.0, center * 0.15), size=n_wave)
            ages.extend(np.clip(wave_ages, 0, None).tolist())

        age_counts = pd.Series(np.round(ages).astype(int)).value_counts().sort_index()
        current_stock = int(rng.integers(3, 15))

        for age, qty in age_counts.items():
            rows.append(
                {
                    "hardware_type": hw,
                    "device_age_months": int(age),
                    "quantity": int(qty),
                    "unit_cost_try": profile["unit_cost"],
                    "holding_cost_rate": profile["holding_cost_rate"],
                    "order_cost_try": profile["order_cost"],
                    "lead_time_days": profile["lead_time_days"],
                    "current_spare_stock": current_stock,
                }
            )
    return pd.DataFrame(rows)


def generate_sample_datasets(
    n_samples_per_type: int = 250,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """API'nin "demo verisi" uç noktası için iki veri setini birlikte üretir.

    Filo tohumu, aynı `seed` girdisinden türetilir (seed + 1); böylece tek
    bir tohum parametresiyle tekrarlanabilir ama birbirinden bağımsız iki
    veri seti elde edilir.
    """
    failure_history = generate_failure_history(n_samples_per_type=n_samples_per_type, seed=seed)
    fleet_inventory = generate_fleet_inventory(seed=seed + 1)
    return failure_history, fleet_inventory


# ===========================================================================
# ÇOK KATEGORİLİ GENİŞLEME
# ===========================================================================
#
# Yukarıdaki HARDWARE_PROFILES, tek kategorili (IT donanımı) ilk sürümün
# sözleşmesidir ve CSV yükleme akışıyla birlikte OLDUĞU GİBİ korunur.
#
# Aşağıdaki CATALOG, veritabanı destekli yeni sürümün kataloğudur: yedi
# kategori, yerleşkeler ve kategoriye göre değişen talep modelleri. Eski
# altı kalem burada da yer alır (aynı `code` değerleriyle), böylece iki
# sözleşme birbiriyle tutarlıdır.

from .enums import Category, CriticalityClass, DemandModelType, SiteType  # noqa: E402

#: BOTAŞ organizasyon yapısı (kamuya açık birim listesi).
#:
#: ÖNEMLİ: Birim adları ve konumları gerçektir; bu birimlere ait STOK, ARIZA
#: ve TÜKETİM verilerinin tamamı sentetiktir ve gerçek envanteri YANSITMAZ.
#: `parent` alanı hiyerarşiyi kurar (Dörtyol Terminali, Petrol İşletmeleri
#: Bölge Müdürlüğü'ne bağlıdır).
SITES: list[dict] = [
    # --- Genel Müdürlük ve merkez birimler ---------------------------------
    {
        "code": "GM", "name": "BOTAŞ Genel Müdürlüğü",
        "site_type": SiteType.GENEL_MUDURLUK.value,
        "city": "Ankara", "district": "Bilkent", "parent": None,
        "description": "Genel Müdürlük ve merkez idari birimler",
    },
    {
        "code": "DGIPI", "name": "Doğal Gaz İletim ve Piyasa İşlemleri Daire Başkanlığı",
        "site_type": SiteType.DAIRE_BASKANLIGI.value,
        "city": "Ankara", "district": "Yapracık", "parent": "GM",
        "description": "İletim şebekesi ve piyasa işlemleri",
    },

    # --- Petrol işletmeleri -------------------------------------------------
    {
        "code": "PIBM", "name": "Petrol İşletmeleri Bölge Müdürlüğü",
        "site_type": SiteType.BOLGE_MUDURLUGU.value,
        "city": "Adana", "district": "Ceyhan", "parent": None,
        "description": "Ham petrol boru hatları ve terminal işletmeciliği",
    },
    {
        "code": "DORTYOL", "name": "Dörtyol Terminali",
        "site_type": SiteType.TERMINAL.value,
        "city": "Hatay", "district": "Dörtyol", "parent": "PIBM",
        "description": "Ham petrol depolama ve yükleme terminali",
    },

    # --- LNG ----------------------------------------------------------------
    {
        "code": "LNG", "name": "LNG İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Tekirdağ", "district": "Marmaraereğlisi", "parent": None,
        "description": "Sıvılaştırılmış doğal gaz terminali",
    },

    # --- Doğal gaz iletim bölge müdürlükleri --------------------------------
    {
        "code": "DGI1", "name": "Doğal Gaz İletim I. Bölge Müdürlüğü",
        "site_type": SiteType.BOLGE_MUDURLUGU.value,
        "city": "Ankara", "district": "Yapracık", "parent": None,
    },
    {
        "code": "DGI2", "name": "Doğal Gaz İletim II. Bölge Müdürlüğü",
        "site_type": SiteType.BOLGE_MUDURLUGU.value,
        "city": "İstanbul", "district": "Pendik", "parent": None,
    },
    {
        "code": "DGI3", "name": "Doğal Gaz İletim III. Bölge Müdürlüğü",
        "site_type": SiteType.BOLGE_MUDURLUGU.value,
        "city": "Kayseri", "district": "Kocasinan", "parent": None,
    },
    {
        "code": "DGI4", "name": "Doğal Gaz İletim IV. Bölge Müdürlüğü",
        "site_type": SiteType.BOLGE_MUDURLUGU.value,
        "city": "Erzurum", "district": None, "parent": None,
    },

    # --- İşletme müdürlükleri ------------------------------------------------
    {
        "code": "TUZGOLU", "name": "Tuz Gölü İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Aksaray", "district": "Sultanhanı", "parent": None,
        "description": "Yeraltı doğal gaz depolama tesisi",
    },
    {
        "code": "SILIVRI", "name": "Silivri İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "İstanbul", "district": "Silivri", "parent": None,
        "description": "Yeraltı doğal gaz depolama tesisi",
    },
    {
        "code": "TRAKYA", "name": "Trakya İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Kırklareli", "district": None, "parent": None,
    },
    {
        "code": "EGE", "name": "Ege İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "İzmir", "district": "Kemalpaşa", "parent": None,
    },
    {
        "code": "GMARMARA", "name": "Güney Marmara İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Bursa", "district": "Osmangazi", "parent": None,
    },
    {
        "code": "AKDENIZ", "name": "Akdeniz İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Kahramanmaraş", "district": None, "parent": None,
    },
    {
        "code": "ORTAANADOLU", "name": "Orta Anadolu İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Konya", "district": "Karatay", "parent": None,
    },
    {
        "code": "KARADENIZ", "name": "Karadeniz İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Samsun", "district": "Çarşamba", "parent": None,
    },
    {
        "code": "GDANADOLU", "name": "Güneydoğu Anadolu İşletme Müdürlüğü",
        "site_type": SiteType.ISLETME_MUDURLUGU.value,
        "city": "Diyarbakır", "district": "Bağlar", "parent": None,
    },

    # --- Bağlı ortaklıklar, iştirakler ve proje birimleri -------------------
    #
    # Bunlar saha işletmesi değil, şirket/ofis niteliğinde birimler. Envanter
    # profilleri de buna göre: ofis donanımı ve gıda var, kaynak elektrodu
    # ve boru segmanı yok.
    {
        "code": "BIL", "name": "BOTAŞ International A.Ş. Genel Müdürlüğü",
        "site_type": SiteType.BAGLI_ORTAKLIK.value,
        "city": "Ankara", "district": "Gölbaşı", "parent": None,
        "description": "Uluslararası boru hattı projeleri (bağlı ortaklık)",
    },
    {
        "code": "TPIC", "name": "Turkish Petroleum International A.Ş.",
        "site_type": SiteType.ISTIRAK.value,
        "city": "Ankara", "district": "Gölbaşı", "parent": None,
        "description": "Petrol arama, sondaj ve mühendislik hizmetleri (iştirak)",
    },
    {
        "code": "TPIC_ANK", "name": "TPIC Ankara Merkez Ofisi",
        "site_type": SiteType.OFIS.value,
        "city": "Ankara", "district": "Gölbaşı", "parent": "TPIC",
        "description": "TPIC merkez ofisi",
    },
    {
        "code": "TPIC_IST", "name": "TPIC İstanbul Ofisi",
        "site_type": SiteType.OFIS.value,
        "city": "İstanbul", "district": "Yeşilköy", "parent": "TPIC",
        "description": "TPIC İstanbul temsilciliği",
    },
    {
        "code": "TANAP_KAM", "name": "TANAP Kamulaştırma Direktörlüğü",
        "site_type": SiteType.PROJE_BIRIMI.value,
        "city": "Ankara", "district": "Çankaya", "parent": None,
        "description": "TANAP güzergâhı kamulaştırma işlemleri (proje birimi)",
    },
]

#: Birim türüne göre hangi malzeme kategorilerinin bulundurulduğu.
#:
#: Her yerleşkede her kalem bulunmaz: bir genel müdürlükte kaynak elektrodu,
#: bir boru hattı terminalinde ofis mobilyası aranmaz. Bu eşleme hem
#: gerçekçilik sağlar hem de analiz matrisini (yerleşke × kalem) makul
#: boyutta tutar — 18 birim × 26 kalem yerine yaklaşık üçte biri.
SITE_TYPE_CATEGORIES: dict[str, list[str]] = {
    SiteType.GENEL_MUDURLUK.value: [
        Category.IT_DONANIM.value, Category.PC_PARCALARI.value,
        Category.ELEKTRONIK.value, Category.MOBILYA.value, Category.GIDA.value,
    ],
    SiteType.DAIRE_BASKANLIGI.value: [
        Category.IT_DONANIM.value, Category.PC_PARCALARI.value,
        Category.ELEKTRONIK.value, Category.MOBILYA.value,
    ],
    SiteType.BOLGE_MUDURLUGU.value: [
        Category.IT_DONANIM.value, Category.PC_PARCALARI.value,
        Category.ELEKTRONIK.value, Category.PPE.value,
        Category.INSAAT_MALZEMELERI.value, Category.GIDA.value,
    ],
    SiteType.ISLETME_MUDURLUGU.value: [
        Category.IT_DONANIM.value, Category.ELEKTRONIK.value,
        Category.PPE.value, Category.INSAAT_MALZEMELERI.value, Category.GIDA.value,
    ],
    SiteType.TERMINAL.value: [
        Category.PPE.value, Category.INSAAT_MALZEMELERI.value,
        Category.ELEKTRONIK.value, Category.GIDA.value,
    ],
    # Bağlı ortaklık ve iştirakler şirket merkezi niteliğinde: ofis
    # donanımı ve gıda var, saha malzemesi (kaynak elektrodu, boru
    # segmanı) yok.
    SiteType.BAGLI_ORTAKLIK.value: [
        Category.IT_DONANIM.value, Category.PC_PARCALARI.value,
        Category.ELEKTRONIK.value, Category.MOBILYA.value, Category.GIDA.value,
    ],
    SiteType.ISTIRAK.value: [
        Category.IT_DONANIM.value, Category.PC_PARCALARI.value,
        Category.ELEKTRONIK.value, Category.MOBILYA.value, Category.GIDA.value,
    ],
    SiteType.OFIS.value: [
        Category.IT_DONANIM.value, Category.PC_PARCALARI.value,
        Category.ELEKTRONIK.value, Category.MOBILYA.value,
    ],
    # Proje birimi ofis ağırlıklı ama saha keşfi de yapıyor: koruyucu
    # ekipman bulunduruyor, inşaat malzemesi bulundurmuyor.
    SiteType.PROJE_BIRIMI.value: [
        Category.IT_DONANIM.value, Category.PC_PARCALARI.value,
        Category.ELEKTRONIK.value, Category.PPE.value,
    ],
}


def categories_for_site(site_type: str) -> list[str]:
    """Bu birim türünde bulundurulan malzeme kategorileri."""
    return SITE_TYPE_CATEGORIES.get(
        site_type, SITE_TYPE_CATEGORIES[SiteType.ISLETME_MUDURLUGU.value]
    )


def site_stocks_item(site_type: str, category: str) -> bool:
    return category in categories_for_site(site_type)

_W = DemandModelType.WEIBULL_RELIABILITY.value
_MA = DemandModelType.TIME_SERIES_MA.value
_WMA = DemandModelType.TIME_SERIES_WMA.value

_VITAL = CriticalityClass.VITAL.value
_ESSENTIAL = CriticalityClass.ESSENTIAL.value
_DESIRABLE = CriticalityClass.DESIRABLE.value

#: Tam katalog. `weibull` alanı yalnızca arıza-tabanlı kalemlerde doludur;
#: zaman serisi kalemlerinde `monthly_demand` (ortalama, değişim katsayısı)
#: kullanılır.
CATALOG: list[dict] = [
    # --- IT Donanımı (arıza tabanlı talep) --------------------------------
    {
        "code": "Ag_Anahtari_Switch", "display_name": "Ağ Anahtarı (Switch)",
        "category": Category.IT_DONANIM.value, "subcategory": "Ağ", "item": "Yönetilebilir switch",
        "unit_cost": 45000, "holding_cost_rate": 0.18, "order_cost": 3500,
        "lead_time_days": 30, "lead_time_std_days": 6,
        "demand_model_type": _W, "criticality": _VITAL, "weibull": (2.3, 96),
    },
    {
        "code": "Sunucu_HDD", "display_name": "Sunucu HDD",
        "category": Category.IT_DONANIM.value, "subcategory": "Depolama", "item": "3.5\" SAS disk",
        "unit_cost": 6500, "holding_cost_rate": 0.22, "order_cost": 1200,
        "lead_time_days": 21, "lead_time_std_days": 5,
        "demand_model_type": _W, "criticality": _ESSENTIAL, "weibull": (2.0, 42),
    },
    {
        "code": "Sunucu_SSD", "display_name": "Sunucu SSD",
        "category": Category.IT_DONANIM.value, "subcategory": "Depolama", "item": "2.5\" NVMe disk",
        "unit_cost": 9500, "holding_cost_rate": 0.20, "order_cost": 1200,
        "lead_time_days": 21, "lead_time_std_days": 5,
        "demand_model_type": _W, "criticality": _ESSENTIAL, "weibull": (1.8, 60),
    },
    {
        "code": "UPS_Batarya", "display_name": "UPS Bataryası",
        "category": Category.IT_DONANIM.value, "subcategory": "Güç", "item": "12V akü",
        "unit_cost": 4200, "holding_cost_rate": 0.25, "order_cost": 1000,
        "lead_time_days": 25, "lead_time_std_days": 7,
        "demand_model_type": _W, "criticality": _VITAL, "weibull": (2.6, 30),
    },

    # --- PC Parçaları (arıza tabanlı) -------------------------------------
    {
        "code": "RAM_Modulu", "display_name": "RAM Modülü",
        "category": Category.PC_PARCALARI.value, "subcategory": "Bellek", "item": "16 GB DDR4",
        "unit_cost": 2800, "holding_cost_rate": 0.15, "order_cost": 800,
        "lead_time_days": 14, "lead_time_std_days": 3,
        "demand_model_type": _W, "criticality": _DESIRABLE, "weibull": (1.3, 72),
    },
    {
        "code": "Ofis_PC_PSU", "display_name": "Ofis PC – Güç Kaynağı",
        "category": Category.PC_PARCALARI.value, "subcategory": "Güç", "item": "500W PSU",
        "unit_cost": 1800, "holding_cost_rate": 0.15, "order_cost": 600,
        "lead_time_days": 10, "lead_time_std_days": 3,
        "demand_model_type": _W, "criticality": _ESSENTIAL, "weibull": (1.5, 54),
    },
    {
        "code": "Dizustu_Batarya", "display_name": "Dizüstü Bataryası",
        "category": Category.PC_PARCALARI.value, "subcategory": "Güç", "item": "Li-ion batarya",
        "unit_cost": 2200, "holding_cost_rate": 0.18, "order_cost": 500,
        "lead_time_days": 18, "lead_time_std_days": 5,
        "demand_model_type": _W, "criticality": _DESIRABLE, "weibull": (2.1, 36),
    },

    # --- Elektronik (arıza tabanlı) ---------------------------------------
    {
        "code": "IP_Telefon", "display_name": "IP Telefon",
        "category": Category.ELEKTRONIK.value, "subcategory": "İletişim", "item": "Masaüstü IP telefon",
        "unit_cost": 3200, "holding_cost_rate": 0.15, "order_cost": 700,
        "lead_time_days": 20, "lead_time_std_days": 6,
        "demand_model_type": _W, "criticality": _ESSENTIAL, "weibull": (1.9, 84),
    },
    {
        "code": "Kamera_CCTV", "display_name": "Güvenlik Kamerası",
        "category": Category.ELEKTRONIK.value, "subcategory": "Güvenlik", "item": "IP CCTV kamera",
        "unit_cost": 7800, "holding_cost_rate": 0.18, "order_cost": 1500,
        "lead_time_days": 35, "lead_time_std_days": 10,
        "demand_model_type": _W, "criticality": _VITAL, "weibull": (1.7, 78),
    },
    {
        "code": "Projeksiyon_Lambasi", "display_name": "Projeksiyon Lambası",
        "category": Category.ELEKTRONIK.value, "subcategory": "Sunum", "item": "Yedek lamba",
        "unit_cost": 5400, "holding_cost_rate": 0.20, "order_cost": 900,
        "lead_time_days": 28, "lead_time_std_days": 8,
        "demand_model_type": _W, "criticality": _DESIRABLE, "weibull": (2.4, 26),
    },

    # --- Gıda (bozulabilir, zaman serisi talebi) --------------------------
    {
        "code": "Su_Damacana", "display_name": "Damacana Su (19 L)",
        "category": Category.GIDA.value, "subcategory": "İçecek", "item": "19 L damacana",
        "unit_cost": 85, "holding_cost_rate": 0.30, "order_cost": 250,
        "lead_time_days": 3, "lead_time_std_days": 1, "shelf_life_days": 180,
        "demand_model_type": _MA, "criticality": _ESSENTIAL, "monthly_demand": (420, 0.18),
    },
    {
        "code": "Kuru_Gida_Paketi", "display_name": "Kuru Gıda Paketi",
        "category": Category.GIDA.value, "subcategory": "Kuru gıda", "item": "Karma paket",
        "unit_cost": 320, "holding_cost_rate": 0.28, "order_cost": 400,
        "lead_time_days": 7, "lead_time_std_days": 2, "shelf_life_days": 365,
        "demand_model_type": _MA, "criticality": _ESSENTIAL, "monthly_demand": (180, 0.15),
    },
    {
        "code": "Taze_Sebze_Meyve", "display_name": "Taze Sebze-Meyve (kg)",
        "category": Category.GIDA.value, "subcategory": "Taze ürün", "item": "Karma sebze-meyve",
        "unit_cost": 45, "holding_cost_rate": 0.35, "order_cost": 300,
        "lead_time_days": 2, "lead_time_std_days": 1, "shelf_life_days": 7,
        "demand_model_type": _WMA, "criticality": _DESIRABLE, "monthly_demand": (950, 0.28),
    },
    {
        "code": "Sut_Urunleri", "display_name": "Süt Ürünleri (kg)",
        "category": Category.GIDA.value, "subcategory": "Soğuk zincir", "item": "Karma süt ürünü",
        "unit_cost": 120, "holding_cost_rate": 0.35, "order_cost": 300,
        "lead_time_days": 3, "lead_time_std_days": 1, "shelf_life_days": 14,
        "demand_model_type": _WMA, "criticality": _DESIRABLE, "monthly_demand": (310, 0.22),
    },

    # --- Mobilya (yavaş devir, periyodik gözden geçirme) -------------------
    {
        "code": "Ofis_Sandalyesi", "display_name": "Ofis Sandalyesi",
        "category": Category.MOBILYA.value, "subcategory": "Oturma", "item": "Ergonomik sandalye",
        "unit_cost": 4800, "holding_cost_rate": 0.12, "order_cost": 2500,
        "lead_time_days": 45, "lead_time_std_days": 12,
        "demand_model_type": _MA, "criticality": _DESIRABLE, "monthly_demand": (14, 0.40),
    },
    {
        "code": "Calisma_Masasi", "display_name": "Çalışma Masası",
        "category": Category.MOBILYA.value, "subcategory": "Masa", "item": "160x80 masa",
        "unit_cost": 7200, "holding_cost_rate": 0.10, "order_cost": 3000,
        "lead_time_days": 60, "lead_time_std_days": 15,
        "demand_model_type": _MA, "criticality": _DESIRABLE, "monthly_demand": (8, 0.45),
    },
    {
        "code": "Dosya_Dolabi", "display_name": "Dosya Dolabı",
        "category": Category.MOBILYA.value, "subcategory": "Depolama", "item": "Çelik dolap",
        "unit_cost": 5600, "holding_cost_rate": 0.10, "order_cost": 2200,
        "lead_time_days": 50, "lead_time_std_days": 14,
        "demand_model_type": _MA, "criticality": _DESIRABLE, "monthly_demand": (6, 0.50),
    },

    # --- Kişisel Koruyucu Ekipman (düşük değer, yüksek kritiklik) ----------
    {
        "code": "Baret", "display_name": "Baret",
        "category": Category.PPE.value, "subcategory": "Baş koruma", "item": "Endüstriyel baret",
        "unit_cost": 380, "holding_cost_rate": 0.15, "order_cost": 350,
        "lead_time_days": 12, "lead_time_std_days": 4,
        "demand_model_type": _MA, "criticality": _VITAL, "monthly_demand": (46, 0.25),
    },
    {
        "code": "Is_Guvenligi_Ayakkabisi", "display_name": "İş Güvenliği Ayakkabısı",
        "category": Category.PPE.value, "subcategory": "Ayak koruma", "item": "Çelik burunlu bot",
        "unit_cost": 1450, "holding_cost_rate": 0.15, "order_cost": 600,
        "lead_time_days": 20, "lead_time_std_days": 6,
        "demand_model_type": _MA, "criticality": _VITAL, "monthly_demand": (38, 0.22),
    },
    {
        "code": "Gaz_Maskesi_Filtre", "display_name": "Gaz Maskesi Filtresi",
        "category": Category.PPE.value, "subcategory": "Solunum", "item": "ABEK1 filtre",
        "unit_cost": 890, "holding_cost_rate": 0.20, "order_cost": 500,
        "lead_time_days": 25, "lead_time_std_days": 8, "shelf_life_days": 1095,
        "demand_model_type": _MA, "criticality": _VITAL, "monthly_demand": (72, 0.30),
    },
    {
        "code": "Yanmaz_Tulum", "display_name": "Yanmaz Tulum",
        "category": Category.PPE.value, "subcategory": "Vücut koruma", "item": "Alev almaz tulum",
        "unit_cost": 2100, "holding_cost_rate": 0.15, "order_cost": 700,
        "lead_time_days": 30, "lead_time_std_days": 9,
        "demand_model_type": _MA, "criticality": _VITAL, "monthly_demand": (22, 0.28),
    },
    {
        "code": "Emniyet_Kemeri", "display_name": "Emniyet Kemeri",
        "category": Category.PPE.value, "subcategory": "Yüksekte çalışma", "item": "Paraşüt tipi kemer",
        "unit_cost": 1900, "holding_cost_rate": 0.15, "order_cost": 650,
        "lead_time_days": 28, "lead_time_std_days": 8,
        "demand_model_type": _MA, "criticality": _VITAL, "monthly_demand": (12, 0.35),
    },

    # --- İnşaat Malzemeleri (proje bazlı, düzensiz/patlamalı talep) --------
    {
        "code": "Celik_Boru_Segmani", "display_name": "Çelik Boru Segmanı",
        "category": Category.INSAAT_MALZEMELERI.value, "subcategory": "Boru", "item": "DN300 segman",
        "unit_cost": 12500, "holding_cost_rate": 0.08, "order_cost": 5000,
        "lead_time_days": 75, "lead_time_std_days": 25,
        "demand_model_type": _WMA, "criticality": _VITAL, "monthly_demand": (18, 0.85),
    },
    {
        "code": "Vana_Aktuatoru", "display_name": "Vana Aktüatörü",
        "category": Category.INSAAT_MALZEMELERI.value, "subcategory": "Armatür", "item": "Elektrikli aktüatör",
        "unit_cost": 34000, "holding_cost_rate": 0.10, "order_cost": 6500,
        "lead_time_days": 90, "lead_time_std_days": 30,
        "demand_model_type": _WMA, "criticality": _VITAL, "monthly_demand": (4, 1.10),
    },
    {
        "code": "Kaynak_Elektrodu", "display_name": "Kaynak Elektrodu (kg)",
        "category": Category.INSAAT_MALZEMELERI.value, "subcategory": "Sarf", "item": "Bazik elektrot",
        "unit_cost": 240, "holding_cost_rate": 0.12, "order_cost": 800,
        "lead_time_days": 21, "lead_time_std_days": 7,
        "demand_model_type": _WMA, "criticality": _ESSENTIAL, "monthly_demand": (260, 0.70),
    },
    {
        "code": "Izolasyon_Malzemesi", "display_name": "İzolasyon Malzemesi (m²)",
        "category": Category.INSAAT_MALZEMELERI.value, "subcategory": "Sarf", "item": "Termal izolasyon",
        "unit_cost": 180, "holding_cost_rate": 0.14, "order_cost": 900,
        "lead_time_days": 30, "lead_time_std_days": 10,
        "demand_model_type": _WMA, "criticality": _ESSENTIAL, "monthly_demand": (340, 0.75),
    },
]

#: Kategori bazlı varsayılan parametreler ve gözden geçirme rejimi.
#: `review_policy` ve Newsvendor maliyetleri politika motorunu yönlendirir.
CATEGORY_DEFAULTS: dict[str, dict] = {
    Category.IT_DONANIM.value: {
        "service_level": 0.95, "review_policy": "CONTINUOUS", "review_period_days": None,
    },
    Category.PC_PARCALARI.value: {
        "service_level": 0.93, "review_policy": "CONTINUOUS", "review_period_days": None,
    },
    Category.ELEKTRONIK.value: {
        "service_level": 0.94, "review_policy": "CONTINUOUS", "review_period_days": None,
    },
    Category.GIDA.value: {
        # Bozulabilir: sık ve küçük sipariş. Bu, literal bir JIT iddiası değil;
        # raf ömrü kısıtının doğal sonucu olarak stok devir hızını yüksek
        # tutma tercihidir (bkz. newsvendor.py).
        "service_level": 0.90, "review_policy": "PERIODIC", "review_period_days": 7,
        "underage_cost_multiplier": 1.6, "overage_cost_multiplier": 0.9,
    },
    Category.MOBILYA.value: {
        "service_level": 0.85, "review_policy": "PERIODIC", "review_period_days": 90,
    },
    Category.PPE.value: {
        # Vital sınıf: stoksuz kalma iş durdurur, hedef servis seviyesi yüksek.
        "service_level": 0.99, "review_policy": "CONTINUOUS", "review_period_days": None,
    },
    Category.INSAAT_MALZEMELERI.value: {
        "service_level": 0.92, "review_policy": "PERIODIC", "review_period_days": 30,
    },
}


def generate_catalog() -> list[dict]:
    """Katalog tanımının kopyasını döndürür (çağıran tarafın değiştirmesine
    karşı korumak için sığ kopya)."""
    return [dict(entry) for entry in CATALOG]


def generate_sites() -> list[dict]:
    return [dict(site) for site in SITES]


#: Birim türüne göre büyüklük çarpanı. Genel Müdürlük en büyük IT filosuna,
#: terminaller daha küçük ama saha ağırlıklı bir envantere sahiptir.
SITE_TYPE_SCALE: dict[str, float] = {
    SiteType.GENEL_MUDURLUK.value: 1.00,
    SiteType.DAIRE_BASKANLIGI.value: 0.55,
    SiteType.BOLGE_MUDURLUGU.value: 0.70,
    SiteType.ISLETME_MUDURLUGU.value: 0.45,
    SiteType.TERMINAL.value: 0.35,
    SiteType.BAGLI_ORTAKLIK.value: 0.50,
    SiteType.ISTIRAK.value: 0.40,
    SiteType.OFIS.value: 0.25,
    SiteType.PROJE_BIRIMI.value: 0.30,
}


def _site_scale(site: dict) -> float:
    return SITE_TYPE_SCALE.get(site.get("site_type", ""), 0.5)


def generate_multi_site_fleet(seed: int = 7) -> list[dict]:
    """Arıza tabanlı kalemler için yerleşke bazlı yaş kohortları üretir.

    Yalnızca `WEIBULL_RELIABILITY` talep modeli kullanan kalemlerin kurulu
    tabanı vardır; gıda veya PPE gibi tüketim kalemlerinin "sahada yaşlanan
    cihazı" yoktur.
    """
    rng = np.random.default_rng(seed)
    rows: list[dict] = []

    for site in SITES:
        scale = _site_scale(site)
        allowed = categories_for_site(site["site_type"])
        for entry in CATALOG:
            if entry["demand_model_type"] != _W or entry["category"] not in allowed:
                continue

            total_units = max(6, int(rng.integers(80, 220) * scale))
            ages: list[float] = []
            for center, weight in PURCHASE_WAVES:
                n_wave = max(1, int(round(total_units * weight)))
                wave_ages = rng.normal(loc=center, scale=max(2.0, center * 0.15), size=n_wave)
                ages.extend(np.clip(wave_ages, 0, None).tolist())

            age_counts = pd.Series(np.round(ages).astype(int)).value_counts().sort_index()
            for age, qty in age_counts.items():
                rows.append(
                    {
                        "site_code": site["code"],
                        "code": entry["code"],
                        "device_age_months": int(age),
                        "quantity": int(qty),
                    }
                )
    return rows


def generate_multi_site_inventory(seed: int = 11) -> list[dict]:
    """Her yerleşke × kalem için depo yedek stok seviyesi üretir.

    Stok seviyeleri, bir kısmının yeniden sipariş noktasının altında kalması
    için bilinçli olarak geniş bir aralıktan çekilir; aksi halde sipariş
    iş akışını gösterecek örnek oluşmaz.
    """
    rng = np.random.default_rng(seed)
    rows: list[dict] = []

    for site in SITES:
        scale = _site_scale(site)
        allowed = categories_for_site(site["site_type"])
        for entry in CATALOG:
            if entry["category"] not in allowed:
                continue
            # Stok seviyeleri, kalemlerin yaklaşık beşte birinin yeniden
            # sipariş noktasının altında kalacağı şekilde ayarlandı: sipariş
            # iş akışını gösterecek kadar tetikleme olsun, ama panel "her şey
            # kırmızı" görünüp uyarıların anlamını yitirmesin.
            if entry["demand_model_type"] == _W:
                base = rng.integers(4, 24)
            else:
                monthly, _ = entry["monthly_demand"]
                base = rng.uniform(monthly * 1.1, monthly * 3.6)

            rows.append(
                {
                    "site_code": site["code"],
                    "code": entry["code"],
                    "quantity_on_hand": round(float(base) * scale, 1),
                }
            )
    return rows


def generate_demand_observations(months: int = 24, seed: int = 13) -> list[dict]:
    """Zaman serisi kalemleri için aylık geçmiş tüketim kayıtları üretir.

    İnşaat malzemeleri için talep bilinçli olarak "patlamalı" (lumpy)
    üretilir: ayların çoğunda sıfıra yakın, proje aylarında yüksek. Bu,
    MRP-lite motorunun neden gerekli olduğunu gösteren desendir.
    """
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    today = datetime(2026, 8, 1)

    for site in SITES:
        scale = _site_scale(site)
        allowed = categories_for_site(site["site_type"])
        for entry in CATALOG:
            if entry["demand_model_type"] == _W or entry["category"] not in allowed:
                continue

            mean, cv = entry["monthly_demand"]
            mean *= scale
            lumpy = entry["category"] == Category.INSAAT_MALZEMELERI.value

            for index in range(months):
                period = today - relativedelta_months(months - index)
                if lumpy:
                    # Ayların ~%30'unda proje var, kalanında talep çok düşük.
                    active = rng.random() < 0.3
                    value = rng.normal(mean * 2.6, mean * cv) if active else rng.normal(mean * 0.1, mean * 0.05)
                else:
                    value = rng.normal(mean, mean * cv)

                rows.append(
                    {
                        "site_code": site["code"],
                        "code": entry["code"],
                        "period_start": period,
                        "quantity_consumed": round(max(0.0, float(value)), 1),
                    }
                )
    return rows


def relativedelta_months(n: int) -> timedelta:
    """`n` ayı yaklaşık gün farkına çevirir.

    dateutil bağımlılığı eklememek için 30,44 günlük ortalama ay kullanılır;
    sentetik veride ay başlangıçlarının birkaç gün kayması analiz açısından
    önemsizdir (kayıtlar aylık kova olarak okunur).
    """
    return timedelta(days=round(n * 30.44))


#: Kök neden dağılımı. Gerçek kurumlarda süreç/yöntem kaynaklı sorunlar
#: baskın olma eğilimindedir; ağırlıklar Pareto deseninin ortaya çıkacağı
#: şekilde seçildi (hepsi eşit olsaydı Pareto analizi bir şey söylemezdi).
#
#: Dağılım bilinçli olarak BASIK DEĞİL, çarpıktır: iki-üç neden olayların
#: yaklaşık %80'ini açıklamalı. Ağırlıklar birbirine yakın olsaydı Pareto
#: analizi "hayati azınlık" diye bir grup bulamaz ve yöntem hiçbir şey
#: göstermezdi.
ROOT_CAUSE_WEIGHTS: dict[str, float] = {
    "YONTEM": 0.42,   # hatalı sipariş noktası, eksik prosedür
    "INSAN": 0.28,    # geç bildirim, eğitim eksikliği
    "MALZEME": 0.14,  # tedarikçi kalitesi, hatalı parti
    "MAKINE": 0.10,   # depo/soğutma arızası
    "OLCUM": 0.06,    # yanlış sayım, kayıt gecikmesi
}

EVENT_TYPE_WEIGHTS: dict[str, float] = {
    "STOCKOUT": 0.55,
    "DELAY": 0.28,
    "QUALITY": 0.10,
    "EXPIRY": 0.07,
}


def generate_stockout_events(
    n_events: int = 48, months_back: int = 12, seed: int = 17
) -> list[dict]:
    """Sentetik stoksuz kalma / gecikme olayları üretir.

    Kök neden dağılımı bilinçli olarak dengesizdir; Pareto analizinin
    "hayati azınlık" tespitini gösterebilmesi için bir veya iki kategorinin
    baskın olması gerekir.

    Raf ömrü aşımı (EXPIRY) yalnızca bozulabilir kalemlerde, kalite reddi
    (QUALITY) ise yalnızca satın alınan fiziksel malzemede anlamlıdır;
    olay tipi kaleme göre kısıtlanır.
    """
    rng = np.random.default_rng(seed)
    perishable = {c["code"] for c in CATALOG if c.get("shelf_life_days")}

    causes = list(ROOT_CAUSE_WEIGHTS)
    cause_p = np.array(list(ROOT_CAUSE_WEIGHTS.values()))
    cause_p = cause_p / cause_p.sum()

    types = list(EVENT_TYPE_WEIGHTS)
    type_p = np.array(list(EVENT_TYPE_WEIGHTS.values()))
    type_p = type_p / type_p.sum()

    today = datetime(2026, 8, 13)
    rows: list[dict] = []

    for _ in range(n_events):
        site = SITES[int(rng.integers(0, len(SITES)))]
        # Olay, yalnızca o birimde gerçekten bulunan bir kalemde olabilir.
        stocked = [c for c in CATALOG if c["category"] in categories_for_site(site["site_type"])]
        if not stocked:
            continue
        entry = stocked[int(rng.integers(0, len(stocked)))]

        event_type = str(rng.choice(types, p=type_p))
        if event_type == "EXPIRY" and entry["code"] not in perishable:
            # Bozulmayan bir kalemde raf ömrü aşımı olamaz.
            event_type = "STOCKOUT"

        days_ago = int(rng.integers(0, months_back * 30))
        rows.append(
            {
                "site_code": site["code"],
                "code": entry["code"],
                "category": entry["category"],
                "event_type": event_type,
                "root_cause": str(rng.choice(causes, p=cause_p)),
                "occurred_at": today - timedelta(days=days_ago),
            }
        )

    return rows


def generate_failure_history_for_catalog(
    n_samples_per_type: int = 250, seed: int = 42
) -> list[dict]:
    """Arıza tabanlı katalog kalemleri için time-to-failure örneklemi."""
    rng = np.random.default_rng(seed)
    rows: list[dict] = []

    for entry in CATALOG:
        if entry["demand_model_type"] != _W:
            continue
        shape, scale = entry["weibull"]
        samples = rng.weibull(shape, size=n_samples_per_type) * scale
        rows.extend(
            {"code": entry["code"], "time_to_failure_months": round(float(s), 2)}
            for s in samples
        )
    return rows
