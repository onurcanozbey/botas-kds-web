"""
ORM Modelleri
==============

Kalıcılık şeması. Alan enumları `core/enums.py`'den gelir — bağımlılık yönü
`db → core` şeklindedir, tersi asla olmaz.

Şema tasarımına dair iki not:

1. **Kurulu taban ile depo stoğu ayrıdır.** Önceki CSV sözleşmesinde bu ikisi
   aynı satırda karışıktı (`device_age_months`/`quantity` sahadaki cihazlar,
   `current_spare_stock` depodaki yedekler). Burada `fleet_cohorts` (sahadaki
   cihazların yaş dağılımı — Weibull talebinin girdisi) ve
   `inventory_snapshots` (depodaki yedek stok — ROP karşılaştırmasının girdisi)
   ayrı tablolardır.

2. **Maliyet parametreleri iki düzeyde tutulur.** `hardware_catalog` kalem
   bazlı değerleri, `category_parameters` kategori bazlı varsayılanları ve
   politika seçimini tutar. Kalem düzeyindeki değer doluysa o kazanır; boşsa
   kategori varsayılanına düşülür (bkz. repositories/parameters.py).
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.enums import (
    AbcClass,
    Category,
    CriticalityClass,
    DemandModelType,
    EventType,
    OrderStatus,
    ReviewPolicy,
    RootCauseCategory,
    UserRole,
)
from .base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# Yerleşkeler ve kullanıcılar
# ---------------------------------------------------------------------------

class Site(Base):
    """Fiziksel yerleşke (tesis). Stok, sipariş ve olaylar yerleşke bazlıdır."""

    __tablename__ = "sites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(255), default=None)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    inventory: Mapped[list["InventorySnapshot"]] = relationship(back_populates="site")
    orders: Mapped[list["Order"]] = relationship(back_populates="site")


class User(Base):
    """Uygulama kullanıcısı. Şifre bcrypt ile hash'lenir, düz metin saklanmaz.

    Kurumsal dizin (LDAP/SSO) bütünleşmesi kapsam dışıdır; bu tablo PoC
    düzeyinde rol ayrımı sağlamak içindir.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default=UserRole.VIEWER.value)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


# ---------------------------------------------------------------------------
# Katalog ve parametreler
# ---------------------------------------------------------------------------

class HardwareCatalog(Base):
    """Envanter kalemi tanımı (kategori/alt kategori/kalem).

    Tablo adı geriye dönük uyumluluk için `hardware_catalog` olarak korundu,
    ancak artık yalnızca IT donanımını değil tüm kategorileri kapsar.
    """

    __tablename__ = "hardware_catalog"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    #: Kalemin makine-okunur benzersiz anahtarı (eski `hardware_type`).
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))

    category: Mapped[str] = mapped_column(String(40), index=True, default=Category.IT_DONANIM.value)
    subcategory: Mapped[str | None] = mapped_column(String(60), default=None)
    item: Mapped[str | None] = mapped_column(String(120), default=None)

    unit_cost_try: Mapped[float] = mapped_column(Float)
    holding_cost_rate: Mapped[float] = mapped_column(Float)
    order_cost_try: Mapped[float] = mapped_column(Float)

    #: Tedarik süresi dağılımı — sabit bir sayı değil, (ortalama, std) çifti.
    lead_time_days: Mapped[float] = mapped_column(Float)
    lead_time_std_days: Mapped[float] = mapped_column(Float, default=0.0)

    demand_model_type: Mapped[str] = mapped_column(
        String(32), default=DemandModelType.WEIBULL_RELIABILITY.value
    )

    #: Raf ömrü (gün). Yalnızca bozulabilir kalemlerde doludur (gıda vb.).
    shelf_life_days: Mapped[int | None] = mapped_column(Integer, default=None)

    #: VED — elle atanır, parasal değerden bağımsızdır.
    criticality_class: Mapped[str] = mapped_column(
        String(16), default=CriticalityClass.ESSENTIAL.value
    )
    #: ABC — yıllık kullanım değerinden otomatik hesaplanır, elle girilmez.
    abc_class: Mapped[str | None] = mapped_column(String(4), default=None)

    #: Weibull motoru için kestirilmiş parametreler (varsa önbelleklenir).
    weibull_shape_k: Mapped[float | None] = mapped_column(Float, default=None)
    weibull_scale_lambda: Mapped[float | None] = mapped_column(Float, default=None)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    fleet_cohorts: Mapped[list["FleetCohort"]] = relationship(
        back_populates="catalog_item", cascade="all, delete-orphan"
    )
    inventory: Mapped[list["InventorySnapshot"]] = relationship(
        back_populates="catalog_item", cascade="all, delete-orphan"
    )


class CategoryParameter(Base):
    """Kategori bazlı maliyet varsayılanları ve stok politikası seçimi."""

    __tablename__ = "category_parameters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category: Mapped[str] = mapped_column(String(40), unique=True, index=True)

    service_level: Mapped[float] = mapped_column(Float, default=0.95)
    review_policy: Mapped[str] = mapped_column(
        String(16), default=ReviewPolicy.CONTINUOUS.value
    )
    #: P-sistemi için gözden geçirme aralığı (gün). CONTINUOUS'ta kullanılmaz.
    review_period_days: Mapped[int | None] = mapped_column(Integer, default=None)

    #: Kalem düzeyinde değer yoksa kullanılacak varsayılanlar.
    default_order_cost_try: Mapped[float | None] = mapped_column(Float, default=None)
    default_holding_cost_rate: Mapped[float | None] = mapped_column(Float, default=None)
    default_lead_time_days: Mapped[float | None] = mapped_column(Float, default=None)
    default_lead_time_std_days: Mapped[float | None] = mapped_column(Float, default=None)

    #: Newsvendor (gıda) için stoksuz kalma ve elde kalma birim maliyetleri.
    underage_cost_try: Mapped[float | None] = mapped_column(Float, default=None)
    overage_cost_try: Mapped[float | None] = mapped_column(Float, default=None)

    annual_horizon_months: Mapped[float] = mapped_column(Float, default=12.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


# ---------------------------------------------------------------------------
# Stok ve talep verisi
# ---------------------------------------------------------------------------

class FleetCohort(Base):
    """Sahadaki KURULU cihazların yaş kohortu — Weibull talebinin girdisi.

    Her satır "şu yerleşkede, şu kalemden, şu yaşta, şu kadar adet var"
    demektir. Depodaki yedek stokla karıştırılmamalıdır.
    """

    __tablename__ = "fleet_cohorts"
    __table_args__ = (
        UniqueConstraint("site_id", "catalog_id", "device_age_months", name="uq_fleet_cohort"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    catalog_id: Mapped[int] = mapped_column(
        ForeignKey("hardware_catalog.id", ondelete="CASCADE"), index=True
    )

    device_age_months: Mapped[int] = mapped_column(Integer)
    quantity: Mapped[int] = mapped_column(Integer)

    catalog_item: Mapped[HardwareCatalog] = relationship(back_populates="fleet_cohorts")


class InventorySnapshot(Base):
    """Yerleşke bazlı DEPO stok seviyesi (yedek adet)."""

    __tablename__ = "inventory_snapshots"
    __table_args__ = (
        UniqueConstraint("site_id", "catalog_id", name="uq_inventory_site_item"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    catalog_id: Mapped[int] = mapped_column(
        ForeignKey("hardware_catalog.id", ondelete="CASCADE"), index=True
    )

    quantity_on_hand: Mapped[float] = mapped_column(Float, default=0.0)
    #: FEFO (gıda) için en yakın son kullanma tarihi.
    earliest_expiry: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)

    site: Mapped[Site] = relationship(back_populates="inventory")
    catalog_item: Mapped[HardwareCatalog] = relationship(back_populates="inventory")


class DemandObservation(Base):
    """Geçmiş tüketim kaydı — zaman serisi talep motorunun girdisi.

    Weibull motoru arıza geçmişinden talep türetir; gıda/mobilya/PPE gibi
    "arıza" kavramının anlamlı olmadığı kategoriler için talep doğrudan
    geçmiş tüketimden kestirilir.
    """

    __tablename__ = "demand_observations"
    __table_args__ = (
        UniqueConstraint("site_id", "catalog_id", "period_start", name="uq_demand_period"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    catalog_id: Mapped[int] = mapped_column(
        ForeignKey("hardware_catalog.id", ondelete="CASCADE"), index=True
    )

    #: Dönemin ilk günü (aylık çözünürlük).
    period_start: Mapped[datetime] = mapped_column(DateTime, index=True)
    quantity_consumed: Mapped[float] = mapped_column(Float)


class FailureRecord(Base):
    """Geçmiş arıza kaydı (time-to-failure, ay) — Weibull uyumunun girdisi."""

    __tablename__ = "failure_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    catalog_id: Mapped[int] = mapped_column(
        ForeignKey("hardware_catalog.id", ondelete="CASCADE"), index=True
    )
    time_to_failure_months: Mapped[float] = mapped_column(Float)


# ---------------------------------------------------------------------------
# Sipariş iş akışı
# ---------------------------------------------------------------------------

class Order(Base):
    """Sipariş kaydı ve durum makinesi.

    ROP tetiklendiğinde sistem otomatik olarak SUGGESTED durumunda bir kayıt
    üretir; sonraki geçişler kullanıcı (Admin) tarafından yapılır.
    """

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    catalog_id: Mapped[int] = mapped_column(
        ForeignKey("hardware_catalog.id", ondelete="CASCADE"), index=True
    )

    status: Mapped[str] = mapped_column(
        String(16), default=OrderStatus.SUGGESTED.value, index=True
    )
    quantity: Mapped[float] = mapped_column(Float)
    unit_cost_try: Mapped[float | None] = mapped_column(Float, default=None)

    #: Öneri anındaki karar bağlamı — sonradan "neden sipariş edilmiş?"
    #: sorusunu yanıtlayabilmek için dondurulur.
    reorder_point_at_creation: Mapped[float | None] = mapped_column(Float, default=None)
    stock_at_creation: Mapped[float | None] = mapped_column(Float, default=None)

    suggested_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    placed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    received_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    note: Mapped[str | None] = mapped_column(Text, default=None)
    created_by: Mapped[str | None] = mapped_column(String(64), default=None)

    site: Mapped[Site] = relationship(back_populates="orders")
    catalog_item: Mapped[HardwareCatalog] = relationship()


# ---------------------------------------------------------------------------
# Olay kayıtları
# ---------------------------------------------------------------------------

class StockoutEvent(Base):
    """Stoksuz kalma / gecikme olayı ve Ishikawa kök neden ataması."""

    __tablename__ = "stockout_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    catalog_id: Mapped[int | None] = mapped_column(
        ForeignKey("hardware_catalog.id", ondelete="SET NULL"), default=None, index=True
    )
    #: Kalem silinse bile kategori bazlı Pareto analizi bozulmasın diye
    #: kategori ayrıca kopyalanır.
    category: Mapped[str] = mapped_column(String(40), index=True)

    event_type: Mapped[str] = mapped_column(String(16), default=EventType.STOCKOUT.value)
    root_cause: Mapped[str] = mapped_column(String(16), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    reported_by: Mapped[str | None] = mapped_column(String(64), default=None)

    site: Mapped[Site] = relationship()
    catalog_item: Mapped[HardwareCatalog | None] = relationship()


class AuditLog(Base):
    """Kim, ne zaman, neyi değiştirdi.

    Admin işlemleri (katalog/parametre değişikliği, sipariş durum geçişi,
    stok girişi) buraya yazılır.
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, index=True)
    username: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40), default=None)
    detail: Mapped[str | None] = mapped_column(Text, default=None)


# Enum sınıflarının import edilmiş sayılması için (linter susturma değil,
# şema okunurluğu açısından hangi enumların kullanıldığını belgeler).
__all__ = [
    "Site",
    "User",
    "HardwareCatalog",
    "CategoryParameter",
    "FleetCohort",
    "InventorySnapshot",
    "DemandObservation",
    "FailureRecord",
    "Order",
    "StockoutEvent",
    "AuditLog",
    "AbcClass",
    "RootCauseCategory",
]
