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
