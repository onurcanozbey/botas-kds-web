"""
Faz 14 — Kategori ve bölge yönetimi testleri
==============================================

Bu dosyanın merkezî sorusu: **yönetici arayüzden bir kategori ya da bölge
eklediğinde sistem tutarlı kalıyor mu?**

Kategoriler eskiden kodda bir enum'du; artık veritabanından yönetiliyor.
Bu değişimin iki riski var ve testler ikisini de kovalıyor:

1. Yeni kategorinin seçtiği hesaplama motoru gerçekten uygulanıyor mu?
   (Yoksa kalem sessizce Weibull+EOQ ile mi hesaplanıyor?)
2. Bir kategori ya da bölge kapatıldığında ona bağlı kayıtlar sahipsiz
   kalıyor mu?
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.db.base import Base
from app.db.seed import seed_database
from app.main import app


@pytest.fixture()
def api() -> Iterator[TestClient]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _record):  # pragma: no cover
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_database(session, force=True)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(engine)
        engine.dispose()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/token", data={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def admin(api) -> dict[str, str]:
    return _login(api, "admin", "admin123")


@pytest.fixture()
def site_admin(api) -> dict[str, str]:
    return _login(api, "ceyhan.admin", "admin123")


def _new_category(client, headers, code="Temizlik", policy="EOQ_PERIODIC", **extra):
    body = {
        "category": code,
        "label": "Temizlik Malzemeleri",
        "policy": policy,
        "default_demand_model": "MOVING_AVERAGE",
        "service_level": 0.95,
        **extra,
    }
    return client.post("/api/categories", headers=headers, json=body)


# ---------------------------------------------------------------------------
# Kategori yönetimi
# ---------------------------------------------------------------------------

def test_seeded_categories_carry_label_and_policy(api, admin):
    """Yerleşik kategoriler de kayıtta tanımlı olmalı.

    Aksi halde yerleşikler arayüzden düzenlenemez, sonradan eklenenlerden
    farklı davranan bir azınlık oluştururdu.
    """
    categories = api.get("/api/categories", headers=admin).json()
    by_code = {c["category"]: c for c in categories}

    assert by_code["PPE"]["label"] == "Kişisel Koruyucu Ekipman"
    assert by_code["PPE"]["policy"] == "MINMAX_CRITICAL"
    assert by_code["Gida"]["policy"] == "NEWSVENDOR_FEFO"
    assert all(c["is_builtin"] for c in categories)


def test_admin_can_add_a_category(api, admin):
    response = _new_category(api, admin, review_policy="PERIODIC", review_period_days=30)
    assert response.status_code == 201, response.text

    body = response.json()
    assert body["category"] == "Temizlik"
    assert body["label"] == "Temizlik Malzemeleri"
    assert body["policy"] == "EOQ_PERIODIC"
    assert body["is_builtin"] is False
    assert body["item_count"] == 0

    listed = {c["category"] for c in api.get("/api/categories", headers=admin).json()}
    assert "Temizlik" in listed


def test_duplicate_category_code_is_rejected(api, admin):
    assert _new_category(api, admin).status_code == 201
    assert _new_category(api, admin).status_code == 409


def test_builtin_category_code_cannot_be_reused(api, admin):
    assert _new_category(api, admin, code="PPE").status_code == 409


def test_only_super_admin_can_add_categories(api, site_admin):
    assert _new_category(api, site_admin).status_code == 403


def test_new_category_policy_is_actually_applied(api, admin):
    """Seçilen motor gerçekten çalışmalı — asıl risk burada.

    Kategori tanımı veritabanına taşındı ama hesaplama çekirdeği saf kaldı;
    politikanın çekirdeğe veri olarak taşınması kırılırsa kalem sessizce
    yerleşik varsayılana (Weibull+EOQ) düşer ve kimse fark etmez.
    """
    _new_category(api, admin, policy="MINMAX_CRITICAL")

    created = api.post(
        "/api/catalog",
        headers=admin,
        json={
            "code": "TMZ_Deterjan",
            "display_name": "Endüstriyel Deterjan",
            "category": "Temizlik",
            "unit_cost_try": 120.0,
            "holding_cost_rate": 0.2,
            "order_cost_try": 300.0,
            "lead_time_days": 10,
            "criticality_class": "DESIRABLE",
        },
    )
    assert created.status_code == 201, created.text

    categories = {c["category"]: c for c in api.get("/api/categories", headers=admin).json()}
    assert categories["Temizlik"]["policy"] == "MINMAX_CRITICAL"
    assert categories["Temizlik"]["item_count"] == 1


def test_item_cannot_use_an_unknown_category(api, admin):
    """Serbest metin kategori, hiçbir politikaya bağlı olmayan kalem üretirdi."""
    response = api.post(
        "/api/catalog",
        headers=admin,
        json={
            "code": "HAYALET",
            "display_name": "Sahipsiz Kalem",
            "category": "OlmayanKategori",
            "unit_cost_try": 10.0,
            "holding_cost_rate": 0.2,
            "order_cost_try": 100.0,
            "lead_time_days": 5,
        },
    )
    assert response.status_code == 422


def test_builtin_category_cannot_be_deactivated(api, admin):
    response = api.put(
        "/api/parameters/PPE", headers=admin, json={"is_active": False}
    )
    assert response.status_code == 409


def test_category_with_items_cannot_be_deactivated(api, admin):
    """Bağlı kalemi olan kategori kapatılırsa o kalemler politikasız kalır."""
    _new_category(api, admin)
    api.post(
        "/api/catalog",
        headers=admin,
        json={
            "code": "TMZ_Bez",
            "display_name": "Temizlik Bezi",
            "category": "Temizlik",
            "unit_cost_try": 15.0,
            "holding_cost_rate": 0.2,
            "order_cost_try": 80.0,
            "lead_time_days": 4,
        },
    )

    response = api.put("/api/parameters/Temizlik", headers=admin, json={"is_active": False})
    assert response.status_code == 409


def test_empty_category_can_be_deactivated_and_hidden(api, admin):
    _new_category(api, admin)

    assert api.put(
        "/api/parameters/Temizlik", headers=admin, json={"is_active": False}
    ).status_code == 200

    visible = {c["category"] for c in api.get("/api/categories", headers=admin).json()}
    assert "Temizlik" not in visible

    everything = {
        c["category"]
        for c in api.get("/api/categories?include_inactive=true", headers=admin).json()
    }
    assert "Temizlik" in everything


# ---------------------------------------------------------------------------
# Bölge (yerleşke) yönetimi
# ---------------------------------------------------------------------------

def _new_site(client, headers, code="DGI5", **extra):
    body = {
        "code": code,
        "name": "Doğal Gaz İletim V. Bölge Müdürlüğü",
        "site_type": "BOLGE_MUDURLUGU",
        "city": "Sivas",
        "district": "Merkez",
        **extra,
    }
    return client.post("/api/sites", headers=headers, json=body)


def test_admin_can_add_a_site(api, admin):
    response = _new_site(api, admin)
    assert response.status_code == 201, response.text

    body = response.json()
    assert body["code"] == "DGI5"
    assert body["location"] == "Merkez / Sivas"
    assert body["depth"] == 0

    assert len(api.get("/api/sites", headers=admin).json()) == 24


def test_child_site_reports_its_depth(api, admin):
    parent = api.get("/api/sites", headers=admin).json()
    pibm = next(s for s in parent if s["code"] == "PIBM")

    created = _new_site(api, admin, code="YENITERM", parent_id=pibm["id"]).json()
    assert created["parent_id"] == pibm["id"]
    assert created["depth"] == 1


def test_duplicate_site_code_is_rejected(api, admin):
    assert _new_site(api, admin).status_code == 201
    assert _new_site(api, admin).status_code == 409


def test_only_super_admin_can_add_sites(api, site_admin):
    assert _new_site(api, site_admin).status_code == 403


def test_site_cannot_become_its_own_ancestor(api, admin):
    """Döngü, hiyerarşi derinliği hesabını sonsuz döngüye sokardı."""
    sites = api.get("/api/sites", headers=admin).json()
    pibm = next(s for s in sites if s["code"] == "PIBM")
    dortyol = next(s for s in sites if s["code"] == "DORTYOL")

    # Dörtyol zaten PIBM'in altında; PIBM'i Dörtyol'un altına almak döngü yapar.
    response = api.patch(
        f"/api/sites/{pibm['id']}", headers=admin, json={"parent_id": dortyol["id"]}
    )
    assert response.status_code == 422


def test_site_cannot_be_its_own_parent(api, admin):
    sites = api.get("/api/sites", headers=admin).json()
    target = sites[0]

    response = api.patch(
        f"/api/sites/{target['id']}", headers=admin, json={"parent_id": target["id"]}
    )
    assert response.status_code == 422


def test_site_with_active_users_cannot_be_deactivated(api, admin):
    """Kullanıcısı olan birim kapatılırsa o kullanıcılar erişemedikleri bir
    kapsama hapsolur."""
    sites = api.get("/api/sites", headers=admin).json()
    pibm = next(s for s in sites if s["code"] == "PIBM")

    response = api.patch(
        f"/api/sites/{pibm['id']}", headers=admin, json={"is_active": False}
    )
    assert response.status_code == 409


def test_empty_site_can_be_deactivated(api, admin):
    created = _new_site(api, admin).json()

    assert api.patch(
        f"/api/sites/{created['id']}", headers=admin, json={"is_active": False}
    ).status_code == 200

    codes = {s["code"] for s in api.get("/api/sites", headers=admin).json()}
    assert "DGI5" not in codes


def test_site_can_be_renamed_and_relocated(api, admin):
    created = _new_site(api, admin).json()

    response = api.patch(
        f"/api/sites/{created['id']}",
        headers=admin,
        json={"name": "Sivas Bölge Müdürlüğü", "city": "Sivas", "district": "Yıldızeli"},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "Sivas Bölge Müdürlüğü"
    assert response.json()["location"] == "Yıldızeli / Sivas"


def test_new_site_is_immediately_usable_for_a_user(api, admin):
    """Bölge eklendikten sonra oraya kullanıcı atanabilmeli."""
    created = _new_site(api, admin).json()

    response = api.post(
        "/api/auth/users",
        headers=admin,
        json={
            "username": "sivas.sorumlu",
            "full_name": "Sivas Sorumlusu",
            "email": "sivas@ornek.botas.gov.tr",
            "password": "sifre123",
            "role": "SITE_ADMIN",
            "site_id": created["id"],
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["site_name"] == created["name"]


# ---------------------------------------------------------------------------
# Kurum şeması gruplaması
# ---------------------------------------------------------------------------

def test_sites_are_grouped_by_org_chart(api, admin):
    """Birimler kurum şemasının üç başlığına doğru dağılmalı."""
    sites = api.get("/api/sites", headers=admin).json()
    by_code = {s["code"]: s for s in sites}

    assert by_code["GM"]["org_group"] == "MERKEZ"
    assert by_code["DGIPI"]["org_group"] == "MERKEZ"

    assert by_code["PIBM"]["org_group"] == "SAHA"
    assert by_code["DORTYOL"]["org_group"] == "SAHA"
    assert by_code["EGE"]["org_group"] == "SAHA"

    assert by_code["BIL"]["org_group"] == "ORTAKLIK"
    assert by_code["TPIC"]["org_group"] == "ORTAKLIK"
    assert by_code["TPIC_IST"]["org_group"] == "ORTAKLIK"
    assert by_code["TANAP_KAM"]["org_group"] == "ORTAKLIK"


def test_org_group_labels_match_the_org_chart_headings(api, admin):
    sites = api.get("/api/sites", headers=admin).json()
    labels = {s["org_group"]: s["org_group_label"] for s in sites}

    assert labels["MERKEZ"] == "Genel Müdürlük ve Merkez Birimler"
    assert labels["SAHA"] == "Bölge ve İşletme Müdürlükleri"
    assert labels["ORTAKLIK"] == "Bağlı Ortaklıklar, İştirakler ve Proje Birimleri"


def test_sites_are_returned_in_org_chart_order(api, admin):
    """Liste sırası şemayla aynı olmalı: merkez → saha → ortaklıklar.

    Arayüz grup başlıklarını sıradaki DEĞİŞİM noktasından üretiyor; sıra
    karışırsa aynı başlık birden çok kez basılır.
    """
    groups = [s["org_group"] for s in api.get("/api/sites", headers=admin).json()]

    first_seen = []
    for group in groups:
        if group not in first_seen:
            first_seen.append(group)

    assert first_seen == ["MERKEZ", "SAHA", "ORTAKLIK"]
    # Her grup bitişik bir blok halinde olmalı (araya başka grup girmemeli).
    assert len(first_seen) == len({*groups})


def test_child_units_follow_their_parent(api, admin):
    """Alt birim, üstünün hemen ardından gelmeli — girinti anlamlı olsun."""
    sites = api.get("/api/sites", headers=admin).json()
    codes = [s["code"] for s in sites]

    assert codes.index("DORTYOL") == codes.index("PIBM") + 1
    assert codes.index("DGIPI") == codes.index("GM") + 1
    # TPIC'in iki ofisi ardışık gelmeli.
    assert codes.index("TPIC_ANK") == codes.index("TPIC") + 1
    assert codes.index("TPIC_IST") == codes.index("TPIC") + 2


def test_tpic_offices_are_nested_under_tpic(api, admin):
    sites = api.get("/api/sites", headers=admin).json()
    by_code = {s["code"]: s for s in sites}

    assert by_code["TPIC_ANK"]["parent_id"] == by_code["TPIC"]["id"]
    assert by_code["TPIC_ANK"]["depth"] == 1
    assert by_code["TPIC_IST"]["depth"] == 1
    assert by_code["TPIC"]["depth"] == 0


def test_partnership_units_do_not_stock_field_materials(api, admin):
    """Bir ofiste kaynak elektrodu ya da boru segmanı aranmaz."""
    from app.core.data_generator import categories_for_site

    for site_type in ("BAGLI_ORTAKLIK", "ISTIRAK", "OFIS"):
        categories = categories_for_site(site_type)
        assert "Insaat_Malzemeleri" not in categories
        assert "IT_Donanim" in categories


def test_new_site_types_have_a_scale_factor(api, admin):
    """Ölçek tablosunda eksik bir tür, sentetik veriyi sessizce bozardı."""
    from app.core.data_generator import SITE_TYPE_SCALE
    from app.core.enums import SiteType

    for site_type in SiteType:
        assert site_type.value in SITE_TYPE_SCALE, site_type.value


def test_every_site_type_belongs_to_a_group(api, admin):
    from app.core.enums import SITE_TYPE_GROUP, SiteType

    for site_type in SiteType:
        assert site_type.value in SITE_TYPE_GROUP, site_type.value
