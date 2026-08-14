"""
Kalıcılık katmanı testleri (Faz 0)
====================================

Şema bütünlüğü, seed tutarlılığı ve şifre/JWT altyapısı.
"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core import data_generator as gen
from app.core.enums import Category, DemandModelType, UserRole
from app.db.models import (
    CategoryParameter,
    DemandObservation,
    FailureRecord,
    FleetCohort,
    HardwareCatalog,
    InventorySnapshot,
    Site,
    User,
)
from app.db.seed import is_seeded, seed_database
from app.security import (
    AuthError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------

def test_seed_populates_every_table(seeded_session):
    assert seeded_session.query(Site).count() == len(gen.SITES)
    assert seeded_session.query(HardwareCatalog).count() == len(gen.CATALOG)
    assert seeded_session.query(User).count() > 5
    assert seeded_session.query(CategoryParameter).count() == len(gen.CATEGORY_DEFAULTS)
    assert seeded_session.query(FleetCohort).count() > 0
    assert seeded_session.query(InventorySnapshot).count() > 0
    assert seeded_session.query(DemandObservation).count() > 0
    assert seeded_session.query(FailureRecord).count() > 0


def test_seed_is_idempotent(db_session):
    first = seed_database(db_session, force=True)
    assert "skipped" not in first

    # İkinci çağrı dolu veritabanına dokunmamalı.
    second = seed_database(db_session)
    assert second == {"skipped": 1}
    assert db_session.query(HardwareCatalog).count() == len(gen.CATALOG)


def test_is_seeded_reflects_state(db_session):
    assert is_seeded(db_session) is False
    seed_database(db_session, force=True)
    assert is_seeded(db_session) is True


def test_all_seven_categories_present(seeded_session):
    categories = set(seeded_session.scalars(select(HardwareCatalog.category)).all())
    assert categories == {c.value for c in Category}


def test_every_category_has_parameters(seeded_session):
    catalog_categories = set(seeded_session.scalars(select(HardwareCatalog.category)).all())
    param_categories = set(seeded_session.scalars(select(CategoryParameter.category)).all())
    assert catalog_categories <= param_categories


def test_ppe_targets_high_service_level(seeded_session):
    """PPE kalemleri Vital'dir; hedef servis seviyesi belirgin şekilde yüksek olmalı."""
    ppe = seeded_session.scalar(
        select(CategoryParameter).where(CategoryParameter.category == Category.PPE.value)
    )
    assert ppe.service_level >= 0.99

    furniture = seeded_session.scalar(
        select(CategoryParameter).where(CategoryParameter.category == Category.MOBILYA.value)
    )
    assert ppe.service_level > furniture.service_level


def test_perishable_items_have_shelf_life(seeded_session):
    food = seeded_session.scalars(
        select(HardwareCatalog).where(HardwareCatalog.category == Category.GIDA.value)
    ).all()
    assert food
    assert all(item.shelf_life_days is not None and item.shelf_life_days > 0 for item in food)


def test_only_weibull_items_have_fleet_cohorts(seeded_session):
    """Gıda veya PPE gibi tüketim kalemlerinin 'sahada yaşlanan cihazı' yoktur."""
    rows = seeded_session.execute(
        select(HardwareCatalog.demand_model_type, func.count(FleetCohort.id))
        .join(FleetCohort, FleetCohort.catalog_id == HardwareCatalog.id)
        .group_by(HardwareCatalog.demand_model_type)
    ).all()

    assert rows, "hiç kohort üretilmemiş"
    for demand_model, count in rows:
        assert demand_model == DemandModelType.WEIBULL_RELIABILITY.value
        assert count > 0


def test_time_series_items_have_demand_history(seeded_session):
    """Arıza tabanlı olmayan her kalem için geçmiş tüketim kaydı olmalı."""
    non_weibull = seeded_session.scalars(
        select(HardwareCatalog.id).where(
            HardwareCatalog.demand_model_type != DemandModelType.WEIBULL_RELIABILITY.value
        )
    ).all()
    assert non_weibull

    with_history = set(
        seeded_session.scalars(select(DemandObservation.catalog_id).distinct()).all()
    )
    assert set(non_weibull) <= with_history


def test_sites_only_stock_their_own_categories(seeded_session):
    """Her yerleşkede her kalem taşınmaz.

    Bir terminalde ofis mobilyası, bir genel müdürlükte kaynak elektrodu
    bulunmaz. Stok kaydının varlığı, o birimin kalemi taşıdığının işaretidir.
    """
    from app.core.data_generator import categories_for_site

    rows = seeded_session.execute(
        select(Site.site_type, HardwareCatalog.category)
        .select_from(InventorySnapshot)
        .join(Site, Site.id == InventorySnapshot.site_id)
        .join(HardwareCatalog, HardwareCatalog.id == InventorySnapshot.catalog_id)
        .distinct()
    ).all()

    assert rows
    for site_type, category in rows:
        assert category in categories_for_site(site_type)

    # Tam kartezyen çarpımdan az olmalı, yoksa filtre çalışmıyor demektir.
    total = seeded_session.query(InventorySnapshot).count()
    assert total < seeded_session.query(Site).count() * seeded_session.query(HardwareCatalog).count()


def test_construction_demand_is_lumpy(seeded_session):
    """İnşaat malzemesi talebi patlamalı olmalı: değişim katsayısı yüksek.

    Bu desen, MRP-lite motorunun neden ayrı bir yol izlediğini doğrular.
    """
    import statistics

    def cv_for(category: str) -> float:
        values = seeded_session.scalars(
            select(DemandObservation.quantity_consumed)
            .join(HardwareCatalog, HardwareCatalog.id == DemandObservation.catalog_id)
            .where(HardwareCatalog.category == category)
        ).all()
        mean = statistics.fmean(values)
        return statistics.pstdev(values) / mean if mean else 0.0

    assert cv_for(Category.INSAAT_MALZEMELERI.value) > cv_for(Category.PPE.value)


# ---------------------------------------------------------------------------
# Şema kısıtları
# ---------------------------------------------------------------------------

def test_catalog_code_is_unique(seeded_session):
    duplicate = HardwareCatalog(
        code="Sunucu_HDD",  # zaten var
        display_name="Kopya",
        category=Category.IT_DONANIM.value,
        unit_cost_try=1.0,
        holding_cost_rate=0.1,
        order_cost_try=1.0,
        lead_time_days=1.0,
    )
    seeded_session.add(duplicate)
    with pytest.raises(IntegrityError):
        seeded_session.commit()
    seeded_session.rollback()


def test_inventory_requires_existing_site(seeded_session):
    """Yabancı anahtar kısıtı açık olmalı (SQLite'ta varsayılan kapalıdır)."""
    item = seeded_session.query(HardwareCatalog).first()
    orphan = InventorySnapshot(site_id=9999, catalog_id=item.id, quantity_on_hand=5)
    seeded_session.add(orphan)
    with pytest.raises(IntegrityError):
        seeded_session.commit()
    seeded_session.rollback()


# ---------------------------------------------------------------------------
# Şifre ve jeton
# ---------------------------------------------------------------------------

def test_password_hash_round_trip():
    hashed = hash_password("gizli-sifre")
    assert hashed != "gizli-sifre"
    assert verify_password("gizli-sifre", hashed) is True
    assert verify_password("yanlis", hashed) is False


def test_password_hash_rejects_overlong_input():
    with pytest.raises(ValueError):
        hash_password("a" * 100)


def test_verify_password_survives_corrupt_hash():
    assert verify_password("herhangi", "bu-bir-hash-degil") is False


def test_seeded_users_can_authenticate(seeded_session):
    from app.config import settings

    admin = seeded_session.scalar(select(User).where(User.username == "admin"))
    assert admin.role == UserRole.ADMIN.value
    assert verify_password(settings.seed_admin_password, admin.password_hash)

    viewer = seeded_session.scalar(select(User).where(User.username == "izleyici"))
    assert viewer.role == UserRole.VIEWER.value


def test_jwt_round_trip():
    token = create_access_token("admin", UserRole.ADMIN)
    payload = decode_access_token(token)
    assert payload["sub"] == "admin"
    assert payload["role"] == UserRole.ADMIN.value


def test_jwt_rejects_tampered_token():
    token = create_access_token("admin", UserRole.ADMIN)
    with pytest.raises(AuthError):
        decode_access_token(token + "bozuk")


def test_jwt_rejects_expired_token():
    token = create_access_token("admin", UserRole.ADMIN, expires_minutes=-1)
    with pytest.raises(AuthError, match="süresi doldu"):
        decode_access_token(token)


def test_seed_creates_stockout_events_with_pareto_skew(seeded_session):
    """Kök neden dağılımı dengesiz olmalı; aksi halde Pareto analizi bir şey
    söylemez (her kategori eşitse 'hayati azınlık' diye bir şey yoktur)."""
    from collections import Counter

    from app.db.models import StockoutEvent

    events = seeded_session.query(StockoutEvent).all()
    assert len(events) > 20

    counts = Counter(e.root_cause for e in events)
    ordered = counts.most_common()
    # En sık görülen kök neden, en seyrek olanın en az iki katı olmalı.
    assert ordered[0][1] >= ordered[-1][1] * 2


def test_expiry_events_only_on_perishable_items(seeded_session):
    """Bozulmayan bir kalemde raf ömrü aşımı olayı üretilmemeli."""
    from app.core.enums import EventType
    from app.db.models import HardwareCatalog, StockoutEvent

    rows = (
        seeded_session.query(StockoutEvent, HardwareCatalog)
        .join(HardwareCatalog, HardwareCatalog.id == StockoutEvent.catalog_id)
        .filter(StockoutEvent.event_type == EventType.EXPIRY.value)
        .all()
    )
    for _event, item in rows:
        assert item.shelf_life_days is not None


def test_root_cause_distribution_yields_meaningful_pareto(seeded_session):
    """En sık iki-üç kök neden olayların ~%80'ini açıklamalı.

    Dağılım basık olsaydı Pareto analizi "hayati azınlık" bulamaz ve yöntem
    hiçbir şey göstermezdi; bu test sentetik verinin analizi anlamlı kılacak
    kadar çarpık kaldığını güvence altına alır.
    """
    from app.repositories.events import pareto

    result = pareto(seeded_session)
    assert result["total_events"] > 0
    # Beş kategoriden en fazla üçü hayati azınlık olmalı.
    assert 1 <= len(result["vital_few"]) <= 3



# ---------------------------------------------------------------------------
# Organizasyon yapısı ve roller
# ---------------------------------------------------------------------------

def test_sites_carry_their_type(seeded_session):
    """Birim türü, hangi kategorileri stokladığını ve grubunu belirler."""
    terminal = seeded_session.scalar(select(Site).where(Site.code == "DORTYOL"))
    bolge = seeded_session.scalar(select(Site).where(Site.code == "PIBM"))

    assert terminal.site_type == "TERMINAL"
    assert bolge.site_type == "BOLGE_MUDURLUGU"


def test_site_records_have_no_parent_link(seeded_session):
    """Birimler düz bir listedir; kayıtlar arası bağ yok."""
    site = seeded_session.scalar(select(Site).where(Site.code == "DORTYOL"))
    assert not hasattr(site, "parent_id")


def test_sites_carry_location_information(seeded_session):
    gm = seeded_session.scalar(select(Site).where(Site.code == "GM"))
    assert gm.city == "Ankara"
    assert gm.district == "Bilkent"
    assert gm.display_location == "Bilkent / Ankara"


def test_site_without_district_still_renders_location(seeded_session):
    """İlçesi girilmemiş birimde konum etiketi yalnızca ili göstermeli."""
    erzurum = seeded_session.scalar(select(Site).where(Site.code == "DGI4"))
    assert erzurum.district is None
    assert erzurum.display_location == "Erzurum"


def test_seeded_roles_cover_every_level(seeded_session):
    from app.core.enums import UserRole

    roles = set(seeded_session.scalars(select(User.role)).all())
    assert UserRole.SUPER_ADMIN.value in roles
    assert UserRole.SITE_ADMIN.value in roles
    assert UserRole.USER.value in roles
    assert UserRole.VIEWER.value in roles


def test_site_scoped_users_have_a_site(seeded_session):
    """Yerleşke yöneticisi ve kullanıcı mutlaka bir birime bağlı olmalı;
    aksi halde hiçbir işlem yapamazlar."""
    from app.core.enums import SITE_SCOPED_ROLES

    scoped = seeded_session.scalars(
        select(User).where(User.role.in_(SITE_SCOPED_ROLES))
    ).all()
    assert scoped
    assert all(u.site_id is not None for u in scoped)


def test_suspended_users_cannot_login(seeded_session):
    """Askıya alınmış hesap giriş yapamamalı.

    Eskiden burada onay bekleyen (PENDING) hesaplar denetleniyordu; kendi
    kaydını oluşturma akışı kaldırıldığından artık bekleyen kayıt üretilmiyor.
    Durum yönetiminin denenebilmesi için seed bir askıdaki hesap bırakıyor.
    """
    from app.core.enums import UserStatus

    suspended = seeded_session.scalars(
        select(User).where(User.status == UserStatus.SUSPENDED.value)
    ).all()
    assert suspended, "durum yönetimini göstermek için askıdaki hesap bulunmalı"
    assert all(not u.can_login for u in suspended)


def test_seed_creates_no_pending_accounts(seeded_session):
    """Hesaplar yönetici tarafından açıldığı için onay bekleyen kayıt yok."""
    from app.core.enums import UserStatus

    pending = seeded_session.scalars(
        select(User).where(User.status == UserStatus.PENDING.value)
    ).all()
    assert pending == []


def test_active_users_can_login(seeded_session):
    from app.core.enums import UserStatus

    active = seeded_session.scalars(
        select(User).where(User.status == UserStatus.ACTIVE.value)
    ).all()
    assert all(u.can_login for u in active)
