"""
Faz 3-4 — Kimlik doğrulama, katalog, sipariş ve olay uç noktaları
===================================================================

Uygulamanın veritabanı bağımlılığı, bellek içi bir SQLite ile değiştirilir;
testler diske dokunmaz ve birbirinden yalıtılmıştır.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.enums import OrderStatus
from app.db.base import Base
from app.db.models import HardwareCatalog, InventorySnapshot, Order, Site, StockoutEvent
from app.db.seed import seed_database
from app.main import app


@pytest.fixture()
def api() -> Iterator[tuple[TestClient, sessionmaker]]:
    """Bellek içi veritabanına bağlı bir TestClient."""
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

    # NOT: burada `import app.db.models` YAZILMAZ — yerel `app` adını FastAPI
    # nesnesinden pakete çevirip gölgeler. Modeller zaten `from app.main import
    # app` ile dolaylı olarak yüklendiğinden metadata hazırdır.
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

    # lifespan çalıştırılmaz (with kullanılmıyor), böylece disk veritabanı
    # oluşturulmaz; bağımlılık geçersiz kılma yeterlidir.
    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client, factory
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
def admin_headers(api) -> dict[str, str]:
    client, _ = api
    return _login(client, "admin", "admin123")


@pytest.fixture()
def viewer_headers(api) -> dict[str, str]:
    client, _ = api
    return _login(client, "izleyici", "viewer123")


@pytest.fixture()
def ceyhan_admin_headers(api) -> dict[str, str]:
    """Petrol İşletmeleri Bölge Müdürlüğü (PIBM) yöneticisi."""
    client, _ = api
    return _login(client, "ceyhan.admin", "admin123")


# ---------------------------------------------------------------------------
# Kimlik doğrulama
# ---------------------------------------------------------------------------

def test_login_returns_token_and_profile(api):
    client, _ = api
    response = client.post(
        "/api/auth/token", data={"username": "admin", "password": "admin123"}
    )
    assert response.status_code == 200

    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "SUPER_ADMIN"
    assert body["user"]["is_admin"] is True
    assert body["user"]["role_label"] == "Sistem Yöneticisi"


def test_login_rejects_wrong_password(api):
    client, _ = api
    response = client.post(
        "/api/auth/token", data={"username": "admin", "password": "yanlis"}
    )
    assert response.status_code == 401


def test_login_does_not_leak_whether_user_exists(api):
    """Var olmayan kullanıcı ile yanlış şifre AYNI mesajı vermeli."""
    client, _ = api
    missing = client.post(
        "/api/auth/token", data={"username": "olmayan", "password": "x"}
    )
    wrong = client.post(
        "/api/auth/token", data={"username": "admin", "password": "yanlis"}
    )
    assert missing.json()["detail"] == wrong.json()["detail"]


def test_me_returns_profile(api, viewer_headers):
    client, _ = api
    response = client.get("/api/auth/me", headers=viewer_headers)
    assert response.status_code == 200
    assert response.json()["is_admin"] is False


def test_protected_endpoint_requires_token(api):
    client, _ = api
    assert client.get("/api/catalog").status_code == 401


def test_invalid_token_is_rejected(api):
    client, _ = api
    response = client.get("/api/catalog", headers={"Authorization": "Bearer sahte"})
    assert response.status_code == 401


# ---------------------------------------------------------------------------
# Rol ayrımı
# ---------------------------------------------------------------------------

def test_viewer_can_read_catalog(api, viewer_headers):
    client, _ = api
    response = client.get("/api/catalog", headers=viewer_headers)
    assert response.status_code == 200
    assert len(response.json()) == 26


def test_viewer_cannot_create_catalog_item(api, viewer_headers):
    """Görüntüleyici 403 almalı — 401 değil; kimliği doğru, yetkisi yok."""
    client, _ = api
    response = client.post(
        "/api/catalog",
        headers=viewer_headers,
        json={
            "code": "Yeni_Kalem", "display_name": "Yeni", "category": "IT_Donanim",
            "unit_cost_try": 100, "holding_cost_rate": 0.2,
            "order_cost_try": 50, "lead_time_days": 10,
        },
    )
    assert response.status_code == 403
    assert "yönetici" in response.json()["detail"].lower()


def test_viewer_cannot_update_parameters(api, viewer_headers):
    client, _ = api
    response = client.put(
        "/api/parameters/IT_Donanim", headers=viewer_headers, json={"service_level": 0.9}
    )
    assert response.status_code == 403


def test_viewer_cannot_read_audit_log(api, viewer_headers):
    client, _ = api
    assert client.get("/api/audit", headers=viewer_headers).status_code == 403


# ---------------------------------------------------------------------------
# Katalog CRUD
# ---------------------------------------------------------------------------

def test_admin_creates_catalog_item(api, admin_headers):
    client, _ = api
    response = client.post(
        "/api/catalog",
        headers=admin_headers,
        json={
            "code": "Test_Kalem", "display_name": "Test Kalemi", "category": "Elektronik",
            "unit_cost_try": 1500, "holding_cost_rate": 0.18,
            "order_cost_try": 400, "lead_time_days": 15, "lead_time_std_days": 4,
            "criticality_class": "ESSENTIAL",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["code"] == "Test_Kalem"
    # Talep modeli belirtilmedi; kategorinin varsayılanı atanmalı.
    assert body["demand_model_type"] == "WEIBULL_RELIABILITY"


def test_duplicate_code_is_rejected(api, admin_headers):
    client, _ = api
    response = client.post(
        "/api/catalog",
        headers=admin_headers,
        json={
            "code": "Sunucu_HDD", "display_name": "Kopya", "category": "IT_Donanim",
            "unit_cost_try": 100, "holding_cost_rate": 0.2,
            "order_cost_try": 50, "lead_time_days": 10,
        },
    )
    assert response.status_code == 409


def test_patch_updates_only_given_fields(api, admin_headers):
    client, _ = api
    items = client.get("/api/catalog", headers=admin_headers).json()
    target = items[0]

    response = client.patch(
        f"/api/catalog/{target['id']}", headers=admin_headers,
        json={"unit_cost_try": 9999},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["unit_cost_try"] == 9999
    assert body["display_name"] == target["display_name"]  # değişmedi


def test_delete_deactivates_rather_than_removing(api, admin_headers):
    client, factory = api
    items = client.get("/api/catalog", headers=admin_headers).json()
    target = items[0]

    assert client.delete(f"/api/catalog/{target['id']}", headers=admin_headers).status_code == 204

    with factory() as session:
        item = session.get(HardwareCatalog, target["id"])
        assert item is not None          # kayıt duruyor
        assert item.is_active is False   # ama pasif


def test_catalog_change_is_audited(api, admin_headers):
    client, _ = api
    items = client.get("/api/catalog", headers=admin_headers).json()
    client.patch(
        f"/api/catalog/{items[0]['id']}", headers=admin_headers, json={"unit_cost_try": 4242}
    )

    audit = client.get("/api/audit", headers=admin_headers).json()
    assert any(entry["action"] == "catalog.update" for entry in audit)
    # Denetim kaydı önce/sonra değerlerini içermeli.
    entry = next(e for e in audit if e["action"] == "catalog.update")
    assert "4242" in entry["detail"]


# ---------------------------------------------------------------------------
# Kategori parametreleri
# ---------------------------------------------------------------------------

def test_categories_expose_policy_rationale(api, viewer_headers):
    client, _ = api
    categories = client.get("/api/categories", headers=viewer_headers).json()
    assert len(categories) == 7

    food = next(c for c in categories if c["category"] == "Gida")
    assert food["policy"] == "NEWSVENDOR_FEFO"
    assert "raf ömrü" in food["policy_rationale"].lower()

    ppe = next(c for c in categories if c["category"] == "PPE")
    assert ppe["policy"] == "MINMAX_CRITICAL"


def test_admin_updates_service_level(api, admin_headers):
    client, _ = api
    response = client.put(
        "/api/parameters/IT_Donanim", headers=admin_headers, json={"service_level": 0.98}
    )
    assert response.status_code == 200
    assert response.json()["service_level"] == 0.98


def test_periodic_policy_requires_review_period(api, admin_headers):
    """Periyodik rejim seçilip aralık verilmezse hesap sessizce varsayılana
    düşmemeli; istek reddedilmeli."""
    client, _ = api
    response = client.put(
        "/api/parameters/IT_Donanim",
        headers=admin_headers,
        json={"review_policy": "PERIODIC"},
    )
    assert response.status_code == 422
    assert "review_period_days" in response.json()["detail"]


# ---------------------------------------------------------------------------
# Katalog analizi
# ---------------------------------------------------------------------------

def test_catalog_analysis_covers_all_sites(api, viewer_headers):
    client, _ = api
    response = client.get("/api/analysis/catalog", headers=viewer_headers)
    assert response.status_code == 200

    body = response.json()
    # Her yerleşkede her kalem taşınmadığı için kombinasyon sayısı
    # kartezyen çarpımdan azdır.
    assert body["kpi"]["site_count"] == 23
    assert body["kpi"]["category_count"] == 7
    assert 0 < len(body["decisions"]) < 18 * 26
    assert set(body["abc_distribution"]) == {"A", "B", "C"}


def test_analysis_can_filter_by_site(api, viewer_headers):
    client, _ = api
    sites = client.get("/api/sites", headers=viewer_headers).json()
    site_id = sites[0]["id"]

    body = client.get(
        f"/api/analysis/catalog?site_id={site_id}", headers=viewer_headers
    ).json()

    assert body["site_code"] == sites[0]["code"]
    assert {d["site_code"] for d in body["decisions"]} == {sites[0]["code"]}


def test_each_category_uses_its_own_engine(api, viewer_headers):
    client, _ = api
    decisions = client.get("/api/analysis/catalog", headers=viewer_headers).json()["decisions"]

    by_category = {}
    for decision in decisions:
        by_category.setdefault(decision["category"], set()).add(decision["policy"])

    assert by_category["Gida"] == {"NEWSVENDOR_FEFO"}
    assert by_category["PPE"] == {"MINMAX_CRITICAL"}
    assert by_category["Insaat_Malzemeleri"] == {"MRP_LITE"}
    assert by_category["Mobilya"] == {"EOQ_PERIODIC"}


def test_decisions_carry_min_max_and_labels(api, viewer_headers):
    client, _ = api
    decision = client.get("/api/analysis/catalog", headers=viewer_headers).json()["decisions"][0]

    assert decision["max_level"] >= decision["min_level"]
    assert decision["policy_label"]
    assert decision["criticality_label"]


def test_overview_aggregates_all_sites(api, viewer_headers):
    client, _ = api
    body = client.get("/api/analysis/overview", headers=viewer_headers).json()

    assert len(body["sites"]) == 23
    assert body["kpi"]["total_stock_value_try"] > 0
    assert sum(s["item_count"] for s in body["sites"]) == body["kpi"]["item_count"]


# ---------------------------------------------------------------------------
# Sipariş iş akışı
# ---------------------------------------------------------------------------

def test_generate_creates_suggestions_for_reorder_items(api, admin_headers):
    client, _ = api
    response = client.post("/api/orders/generate", headers=admin_headers)
    assert response.status_code == 200

    body = response.json()
    assert body["created"]
    assert all(order["status"] == "SUGGESTED" for order in body["created"])
    assert all(order["quantity"] > 0 for order in body["created"])


def test_generate_is_idempotent(api, admin_headers):
    """İkinci çağrı, zaten açık siparişi olan kalemler için yeni kayıt açmamalı."""
    client, _ = api
    first = client.post("/api/orders/generate", headers=admin_headers).json()
    second = client.post("/api/orders/generate", headers=admin_headers).json()

    assert len(first["created"]) > 0
    assert len(second["created"]) == 0
    assert second["skipped_existing"] > 0


def test_viewer_cannot_generate_orders(api, viewer_headers):
    client, _ = api
    assert client.post("/api/orders/generate", headers=viewer_headers).status_code == 403


def test_order_board_has_two_columns(api, admin_headers):
    """Pano yalnızca eylem bekleyen durumları gösterir.

    TESLİM ALINDI ve İPTAL EDİLDİ uç durumdur; panoda süresiz birikmesinler
    diye Sipariş Geçmişi sayfasına taşındı (bkz. `test_received_orders_
    disappear_from_the_board_and_appear_in_history`).
    """
    client, _ = api
    client.post("/api/orders/generate", headers=admin_headers)
    board = client.get("/api/orders/board", headers=admin_headers).json()

    assert [c["status"] for c in board["columns"]] == ["SUGGESTED", "PLACED"]
    assert board["columns"][0]["label"] == "Önerildi"


def test_received_orders_disappear_from_the_board_and_appear_in_history(
    api, admin_headers
):
    client, _ = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]
    client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "PLACED"},
    )
    client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "RECEIVED"},
    )

    board = client.get("/api/orders/board", headers=admin_headers).json()
    board_ids = {o["id"] for column in board["columns"] for o in column["orders"]}
    assert order["id"] not in board_ids

    history = client.get(
        "/api/orders?status=RECEIVED&status=CANCELLED", headers=admin_headers
    ).json()
    assert order["id"] in {o["id"] for o in history}


def test_cancelled_orders_also_appear_in_history(api, admin_headers):
    client, _ = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]
    client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "CANCELLED"},
    )

    history = client.get(
        "/api/orders?status=RECEIVED&status=CANCELLED", headers=admin_headers
    ).json()
    assert order["id"] in {o["id"] for o in history}

    received_only = client.get("/api/orders?status=RECEIVED", headers=admin_headers).json()
    assert order["id"] not in {o["id"] for o in received_only}


# ---------------------------------------------------------------------------
# Öneri sıfırlama
# ---------------------------------------------------------------------------

def test_reset_cancels_only_suggested_orders(api, admin_headers):
    """Sıfırlama yalnızca ÖNERİLDİ kayıtları etkiler, VERİLDİ olanı değil."""
    client, _ = api
    created = client.post("/api/orders/generate", headers=admin_headers).json()["created"]
    assert len(created) > 1, "test için birden çok öneri gerekiyor"

    placed_id = created[0]["id"]
    client.post(
        f"/api/orders/{placed_id}/transition", headers=admin_headers,
        json={"to_status": "PLACED"},
    )

    response = client.post("/api/orders/reset-suggestions", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["cancelled_count"] == len(created) - 1

    orders = {o["id"]: o for o in client.get("/api/orders", headers=admin_headers).json()}
    assert orders[placed_id]["status"] == "PLACED"
    for order in created[1:]:
        assert orders[order["id"]]["status"] == "CANCELLED"


def test_reset_lets_suggestions_regenerate(api, admin_headers):
    """Sıfırlamadan sonra 'Öneri Üret' aynı kalemler için yeniden öneri üretmeli.

    Öneri üretimi zaten AÇIK bir siparişi olan kalemi atlar (bkz.
    `test_generate_is_idempotent`); sıfırlama bu birikimi temizlediği için
    ikinci "Öneri Üret" çağrısı boş dönmemeli.
    """
    client, _ = api
    first = client.post("/api/orders/generate", headers=admin_headers).json()["created"]
    assert first

    client.post("/api/orders/reset-suggestions", headers=admin_headers)

    second = client.post("/api/orders/generate", headers=admin_headers).json()["created"]
    assert len(second) == len(first)


def test_reset_with_no_suggestions_is_a_no_op(api, admin_headers):
    client, _ = api
    response = client.post("/api/orders/reset-suggestions", headers=admin_headers)

    assert response.status_code == 200
    assert response.json() == {"cancelled_count": 0, "message": "Sıfırlanacak öneri yok."}


def test_reset_does_not_touch_stock(api, admin_headers):
    """Sıfırlama bir iptaldir, teslim alım değildir — stok seviyesi değişmemeli."""
    client, factory = api
    created = client.post("/api/orders/generate", headers=admin_headers).json()["created"]
    order = created[0]

    with factory() as session:
        snapshot = session.scalar(
            select(InventorySnapshot).where(
                InventorySnapshot.site_id == order["site_id"],
                InventorySnapshot.catalog_id == order["catalog_id"],
            )
        )
        before = float(snapshot.quantity_on_hand)

    client.post("/api/orders/reset-suggestions", headers=admin_headers)

    with factory() as session:
        snapshot = session.scalar(
            select(InventorySnapshot).where(
                InventorySnapshot.site_id == order["site_id"],
                InventorySnapshot.catalog_id == order["catalog_id"],
            )
        )
        assert float(snapshot.quantity_on_hand) == pytest.approx(before)


def test_viewer_cannot_reset_suggestions(api, viewer_headers):
    client, _ = api
    response = client.post("/api/orders/reset-suggestions", headers=viewer_headers)
    assert response.status_code == 403


def test_site_admin_reset_is_scoped_to_own_site(api, admin_headers, ceyhan_admin_headers):
    """Yerleşke yöneticisinin sıfırlaması başka birimin önerilerine dokunmamalı."""
    client, _ = api
    client.post("/api/orders/generate", headers=admin_headers)

    all_orders = client.get("/api/orders", headers=admin_headers).json()
    own_site = [o for o in all_orders if o["status"] == "SUGGESTED" and o["site_code"] == "PIBM"]
    other_site = [o for o in all_orders if o["status"] == "SUGGESTED" and o["site_code"] != "PIBM"]
    assert own_site, "test için Ceyhan biriminde en az bir öneri gerekiyor"
    assert other_site, "test için başka bir birimde de öneri gerekiyor"

    client.post("/api/orders/reset-suggestions", headers=ceyhan_admin_headers)

    after = {o["id"]: o["status"] for o in client.get("/api/orders", headers=admin_headers).json()}
    assert all(after[o["id"]] == "CANCELLED" for o in own_site)
    assert all(after[o["id"]] == "SUGGESTED" for o in other_site)


def test_full_order_lifecycle_updates_stock(api, admin_headers):
    client, factory = api
    created = client.post("/api/orders/generate", headers=admin_headers).json()["created"]
    order = created[0]

    with factory() as session:
        snapshot = session.scalar(
            select(InventorySnapshot).where(
                InventorySnapshot.site_id == order["site_id"],
                InventorySnapshot.catalog_id == order["catalog_id"],
            )
        )
        before = float(snapshot.quantity_on_hand)

    placed = client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "PLACED"},
    )
    assert placed.status_code == 200
    assert placed.json()["placed_at"] is not None

    received = client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "RECEIVED"},
    )
    assert received.status_code == 200

    with factory() as session:
        snapshot = session.scalar(
            select(InventorySnapshot).where(
                InventorySnapshot.site_id == order["site_id"],
                InventorySnapshot.catalog_id == order["catalog_id"],
            )
        )
        assert float(snapshot.quantity_on_hand) == pytest.approx(before + order["quantity"])


def test_cannot_skip_from_suggested_to_received(api, admin_headers):
    client, _ = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]

    response = client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "RECEIVED"},
    )
    assert response.status_code == 409
    assert "geçilemez" in response.json()["detail"]


def test_received_order_cannot_transition_again(api, admin_headers):
    client, _ = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]
    client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "PLACED"},
    )
    client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "RECEIVED"},
    )

    response = client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "CANCELLED"},
    )
    assert response.status_code == 409
    assert "değiştirilemez" in response.json()["detail"]


def test_transition_to_same_status_is_rejected(api, admin_headers):
    client, _ = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]

    response = client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "SUGGESTED"},
    )
    assert response.status_code == 409
    assert "zaten" in response.json()["detail"]


def test_allowed_transitions_are_exposed(api, admin_headers):
    client, _ = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]
    assert set(order["allowed_transitions"]) == {"PLACED", "CANCELLED"}


# ---------------------------------------------------------------------------
# Stok girişi
# ---------------------------------------------------------------------------

def test_stock_entry_increases_quantity(api, admin_headers):
    client, _ = api
    inventory = client.get("/api/inventory", headers=admin_headers).json()
    row = inventory[0]

    response = client.post(
        "/api/stock-entries", headers=admin_headers,
        json={"site_id": row["site_id"], "catalog_id": row["catalog_id"], "quantity": 25},
    )
    assert response.status_code == 200

    body = response.json()
    assert body["new_quantity"] == pytest.approx(row["quantity_on_hand"] + 25, abs=0.2)
    assert body["closed_order_id"] is None


def test_stock_entry_closes_linked_order_without_double_counting(api, admin_headers):
    """Sipariş kapanışı stoğu kendisi artırır; giriş formu tekrar eklememeli."""
    client, factory = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]
    client.post(
        f"/api/orders/{order['id']}/transition", headers=admin_headers,
        json={"to_status": "PLACED"},
    )

    with factory() as session:
        snapshot = session.scalar(
            select(InventorySnapshot).where(
                InventorySnapshot.site_id == order["site_id"],
                InventorySnapshot.catalog_id == order["catalog_id"],
            )
        )
        before = float(snapshot.quantity_on_hand)

    response = client.post(
        "/api/stock-entries", headers=admin_headers,
        json={
            "site_id": order["site_id"], "catalog_id": order["catalog_id"],
            "quantity": order["quantity"], "order_id": order["id"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["closed_order_id"] == order["id"]
    # Tam olarak sipariş miktarı kadar artmalı, iki katı değil.
    assert body["new_quantity"] == pytest.approx(before + order["quantity"])

    with factory() as session:
        assert session.get(Order, order["id"]).status == OrderStatus.RECEIVED.value


def test_stock_entry_rejects_negative_quantity(api, admin_headers):
    client, _ = api
    inventory = client.get("/api/inventory", headers=admin_headers).json()
    row = inventory[0]

    response = client.post(
        "/api/stock-entries", headers=admin_headers,
        json={"site_id": row["site_id"], "catalog_id": row["catalog_id"], "quantity": -5},
    )
    assert response.status_code == 422


def test_stock_entry_rejects_unknown_site(api, admin_headers):
    client, _ = api
    inventory = client.get("/api/inventory", headers=admin_headers).json()

    response = client.post(
        "/api/stock-entries", headers=admin_headers,
        json={"site_id": 9999, "catalog_id": inventory[0]["catalog_id"], "quantity": 5},
    )
    assert response.status_code == 422
    assert "Yerleşke bulunamadı" in response.json()["detail"]


def test_stock_entry_rejects_mismatched_order(api, admin_headers):
    """Sipariş, girilen kalem/yerleşkeyle eşleşmiyorsa reddedilmeli."""
    client, _ = api
    order = client.post("/api/orders/generate", headers=admin_headers).json()["created"][0]
    inventory = client.get("/api/inventory", headers=admin_headers).json()
    other = next(r for r in inventory if r["catalog_id"] != order["catalog_id"])

    response = client.post(
        "/api/stock-entries", headers=admin_headers,
        json={
            "site_id": other["site_id"], "catalog_id": other["catalog_id"],
            "quantity": 5, "order_id": order["id"],
        },
    )
    assert response.status_code == 422
    assert "eşleşmiyor" in response.json()["detail"]


def test_viewer_cannot_create_stock_entry(api, viewer_headers):
    client, _ = api
    response = client.post(
        "/api/stock-entries", headers=viewer_headers,
        json={"site_id": 1, "catalog_id": 1, "quantity": 5},
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Kök neden olayları ve Pareto
# ---------------------------------------------------------------------------

def _log_event(client, headers, site_id, category, root_cause, event_type="STOCKOUT"):
    return client.post(
        "/api/events", headers=headers,
        json={
            "site_id": site_id, "category": category,
            "root_cause": root_cause, "event_type": event_type,
        },
    )


@pytest.fixture()
def cleared_events(api):
    """Olay tablosunu boşaltır.

    Seed, Pareto ekranının boş açılmaması için 48 örnek olay üretir; bu
    testler kendi verilerini ölçtüğünden temiz bir tablodan başlamaları
    gerekir.
    """
    _, factory = api
    with factory() as session:
        session.query(StockoutEvent).delete()
        session.commit()


def test_event_logging_and_pareto_ordering(api, admin_headers, cleared_events):
    client, _ = api
    site_id = client.get("/api/sites", headers=admin_headers).json()[0]["id"]

    for _ in range(5):
        _log_event(client, admin_headers, site_id, "Gida", "YONTEM")
    for _ in range(3):
        _log_event(client, admin_headers, site_id, "PPE", "INSAN")
    _log_event(client, admin_headers, site_id, "IT_Donanim", "MAKINE")

    pareto = client.get("/api/events/pareto", headers=admin_headers).json()

    assert pareto["total_events"] == 9
    # Çubuklar frekansa göre azalan sırada olmalı.
    counts = [bar["count"] for bar in pareto["bars"]]
    assert counts == sorted(counts, reverse=True)
    assert pareto["bars"][0]["root_cause"] == "YONTEM"
    assert pareto["bars"][0]["label"] == "Yöntem"
    # Kümülatif pay 1'e ulaşmalı.
    assert pareto["bars"][-1]["cumulative_share"] == pytest.approx(1.0, abs=1e-3)


def test_pareto_identifies_vital_few(api, admin_headers, cleared_events):
    client, _ = api
    site_id = client.get("/api/sites", headers=admin_headers).json()[0]["id"]

    for _ in range(8):
        _log_event(client, admin_headers, site_id, "Gida", "YONTEM")
    _log_event(client, admin_headers, site_id, "PPE", "INSAN")
    _log_event(client, admin_headers, site_id, "PPE", "OLCUM")

    pareto = client.get("/api/events/pareto", headers=admin_headers).json()
    assert "YONTEM" in pareto["vital_few"]
    assert len(pareto["vital_few"]) < 5


def test_pareto_handles_no_events(api, viewer_headers, cleared_events):
    """Hiç olay yokken de geçerli bir yapı dönmeli; arayüz özel durum işlemesin."""
    client, _ = api
    pareto = client.get("/api/events/pareto", headers=viewer_headers).json()
    assert pareto["total_events"] == 0
    assert pareto["bars"] == []
    assert pareto["vital_few"] == []


def test_seeded_events_are_available_out_of_the_box(api, viewer_headers):
    """Seed, Pareto ekranının boş açılmaması için örnek olay üretmeli."""
    client, _ = api
    pareto = client.get("/api/events/pareto", headers=viewer_headers).json()
    assert pareto["total_events"] > 20
    assert 1 <= len(pareto["vital_few"]) <= 3


def test_event_rejects_invalid_root_cause(api, admin_headers):
    client, _ = api
    site_id = client.get("/api/sites", headers=admin_headers).json()[0]["id"]
    response = _log_event(client, admin_headers, site_id, "Gida", "GECERSIZ")
    assert response.status_code == 422


def test_events_can_be_filtered_by_site(api, admin_headers, cleared_events):
    client, _ = api
    sites = client.get("/api/sites", headers=admin_headers).json()
    _log_event(client, admin_headers, sites[0]["id"], "Gida", "INSAN")
    _log_event(client, admin_headers, sites[1]["id"], "PPE", "MAKINE")

    filtered = client.get(
        f"/api/events?site_id={sites[0]['id']}", headers=admin_headers
    ).json()
    assert len(filtered) == 1
    assert filtered[0]["site_code"] == sites[0]["code"]


# ---------------------------------------------------------------------------
# Geriye uyumluluk
# ---------------------------------------------------------------------------

def test_legacy_csv_endpoints_still_work_without_auth(api):
    """v1 akışı kimlik doğrulama gerektirmemeye devam etmeli."""
    client, _ = api
    assert client.get("/api/health").status_code == 200
    assert client.post("/api/sample-data", json={"n_samples_per_type": 40}).status_code == 200
