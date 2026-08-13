"""
Faz 9 — Kayıt, onay ve kapsam denetimi testleri
=================================================

Bu dosyanın merkezi sorusu: **bir kullanıcı kendi yerleşkesi dışına
çıkabiliyor mu?** Yetki arayüzde menü gizleyerek değil API'de zorlandığı
için, testler doğrudan uç noktaları çağırır.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.enums import UserStatus
from app.db.base import Base
from app.db.models import Site, User
from app.db.seed import seed_database
from app.main import app


@pytest.fixture()
def api() -> Iterator[tuple[TestClient, sessionmaker]]:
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
def super_admin(api):
    client, _ = api
    return _login(client, "admin", "admin123")


@pytest.fixture()
def ceyhan_admin(api):
    """Petrol İşletmeleri Bölge Müdürlüğü yöneticisi."""
    client, _ = api
    return _login(client, "ceyhan.admin", "admin123")


@pytest.fixture()
def lng_admin(api):
    client, _ = api
    return _login(client, "lng.admin", "admin123")


@pytest.fixture()
def ceyhan_user(api):
    client, _ = api
    return _login(client, "ceyhan.kullanici", "kullanici123")


def _site_id(client, headers, code: str) -> int:
    sites = client.get("/api/sites", headers=headers).json()
    return next(s["id"] for s in sites if s["code"] == code)


# ---------------------------------------------------------------------------
# Yerleşke hiyerarşisi
# ---------------------------------------------------------------------------

def test_sites_expose_hierarchy_and_location(api, super_admin):
    client, _ = api
    sites = client.get("/api/sites", headers=super_admin).json()

    assert len(sites) == 18

    terminal = next(s for s in sites if s["code"] == "DORTYOL")
    parent = next(s for s in sites if s["code"] == "PIBM")

    assert terminal["parent_id"] == parent["id"]
    assert terminal["parent_name"] == parent["name"]
    assert terminal["depth"] == 1
    assert parent["depth"] == 0
    assert terminal["location"] == "Dörtyol / Hatay"
    assert terminal["site_type_label"] == "Terminal"


def test_genel_mudurluk_is_a_root_unit(api, super_admin):
    client, _ = api
    sites = client.get("/api/sites", headers=super_admin).json()
    gm = next(s for s in sites if s["code"] == "GM")

    assert gm["parent_id"] is None
    assert gm["site_type"] == "GENEL_MUDURLUK"
    assert gm["location"] == "Bilkent / Ankara"


# ---------------------------------------------------------------------------
# Profil ve kapsam bilgisi
# ---------------------------------------------------------------------------

def test_profile_reports_scope(api, ceyhan_admin, super_admin):
    client, _ = api

    scoped = client.get("/api/auth/me", headers=ceyhan_admin).json()
    assert scoped["role"] == "SITE_ADMIN"
    assert scoped["is_admin"] is True
    assert scoped["is_super_admin"] is False
    assert scoped["is_site_scoped"] is True
    assert scoped["site_code"] == "PIBM"

    unscoped = client.get("/api/auth/me", headers=super_admin).json()
    assert unscoped["is_super_admin"] is True
    assert unscoped["is_site_scoped"] is False


# ---------------------------------------------------------------------------
# Kapsam kısıtı — okuma
# ---------------------------------------------------------------------------

def test_site_admin_sees_only_own_site_inventory(api, ceyhan_admin):
    client, _ = api
    rows = client.get("/api/inventory", headers=ceyhan_admin).json()

    assert rows
    assert {r["site_code"] for r in rows} == {"PIBM"}


def test_site_admin_cannot_query_another_site(api, ceyhan_admin):
    """Başka yerleşkenin verisini istemek 403 dönmeli — boş liste değil.

    Sessizce boş dönmek, kullanıcının 'veri yok' sanmasına yol açardı;
    açık ret daha dürüst."""
    client, _ = api
    lng_id = 5  # seed sırası: GM, DGIPI, PIBM, DORTYOL, LNG

    response = client.get(f"/api/inventory?site_id={lng_id}", headers=ceyhan_admin)
    assert response.status_code == 403
    assert "kendi yerleşkeniz" in response.json()["detail"].lower()


def test_site_admin_analysis_is_scoped(api, ceyhan_admin):
    client, _ = api
    body = client.get("/api/analysis/catalog", headers=ceyhan_admin).json()

    assert body["site_code"] == "PIBM"
    assert {d["site_code"] for d in body["decisions"]} == {"PIBM"}


def test_super_admin_sees_every_site(api, super_admin):
    client, _ = api
    body = client.get("/api/analysis/catalog", headers=super_admin).json()
    assert body["kpi"]["site_count"] == 18


def test_site_admin_order_board_is_scoped(api, ceyhan_admin, super_admin):
    client, _ = api
    # Sistem yöneticisi tüm yerleşkeler için öneri üretir.
    client.post("/api/orders/generate", headers=super_admin)

    board = client.get("/api/orders/board", headers=ceyhan_admin).json()
    codes = {o["site_code"] for column in board["columns"] for o in column["orders"]}
    assert codes <= {"PIBM"}


# ---------------------------------------------------------------------------
# Kapsam kısıtı — yazma
# ---------------------------------------------------------------------------

def test_site_admin_cannot_enter_stock_for_another_site(api, ceyhan_admin, super_admin):
    client, _ = api
    lng_rows = client.get("/api/inventory?site_id=5", headers=super_admin).json()
    assert lng_rows, "LNG yerleşkesinde stok kaydı bulunmalı"
    target = lng_rows[0]

    response = client.post(
        "/api/stock-entries",
        headers=ceyhan_admin,
        json={
            "site_id": target["site_id"],
            "catalog_id": target["catalog_id"],
            "quantity": 10,
        },
    )
    assert response.status_code == 403


def test_site_admin_can_enter_stock_for_own_site(api, ceyhan_admin):
    client, _ = api
    rows = client.get("/api/inventory", headers=ceyhan_admin).json()
    target = rows[0]

    response = client.post(
        "/api/stock-entries",
        headers=ceyhan_admin,
        json={
            "site_id": target["site_id"],
            "catalog_id": target["catalog_id"],
            "quantity": 12,
        },
    )
    assert response.status_code == 200
    assert response.json()["added_quantity"] == 12


def test_site_admin_cannot_transition_another_sites_order(api, ceyhan_admin, super_admin):
    client, _ = api
    created = client.post("/api/orders/generate", headers=super_admin).json()["created"]
    foreign = next(o for o in created if o["site_code"] != "PIBM")

    response = client.post(
        f"/api/orders/{foreign['id']}/transition",
        headers=ceyhan_admin,
        json={"to_status": "PLACED"},
    )
    assert response.status_code == 403


def test_site_admin_cannot_manage_catalog(api, ceyhan_admin):
    """Katalog ve parametreler sistem geneli ayarlardır; yerleşke yöneticisi
    değiştiremez."""
    client, _ = api
    response = client.put(
        "/api/parameters/IT_Donanim", headers=ceyhan_admin, json={"service_level": 0.9}
    )
    assert response.status_code == 403
    assert "sistem yöneticisi" in response.json()["detail"].lower()


def test_plain_user_cannot_perform_admin_actions(api, ceyhan_user):
    client, _ = api
    assert client.post("/api/orders/generate", headers=ceyhan_user).status_code == 403
    assert client.get("/api/audit", headers=ceyhan_user).status_code == 403


# ---------------------------------------------------------------------------
# Kayıt akışı
# ---------------------------------------------------------------------------

def _register(client, username: str, site_id: int, role: str = "USER"):
    return client.post(
        "/api/auth/register",
        json={
            "username": username,
            "full_name": "Test Kullanıcısı",
            "email": f"{username}@ornek.botas.gov.tr",
            "password": "sifre123",
            "site_id": site_id,
            "requested_role": role,
        },
    )


def test_registration_creates_pending_account(api, super_admin):
    client, factory = api
    site_id = _site_id(client, super_admin, "EGE")

    response = _register(client, "yeni.kullanici", site_id)
    assert response.status_code == 201

    body = response.json()
    assert body["status"] == "PENDING"
    assert "onay" in body["message"].lower()

    with factory() as session:
        user = session.scalar(select(User).where(User.username == "yeni.kullanici"))
        assert user.status == UserStatus.PENDING.value
        assert user.site_id == site_id


def test_pending_account_cannot_login(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    _register(client, "bekleyen", site_id)

    response = client.post(
        "/api/auth/token", data={"username": "bekleyen", "password": "sifre123"}
    )
    assert response.status_code == 403
    assert "onaylanmadı" in response.json()["detail"]


def test_registration_rejects_duplicate_username(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    response = _register(client, "admin", site_id)
    assert response.status_code == 409


def test_registration_rejects_unknown_site(api):
    client, _ = api
    response = _register(client, "hayalet", 9999)
    assert response.status_code == 422


def test_registration_rejects_super_admin_request(api, super_admin):
    """Kimse kendini sistem yöneticisi olarak kaydedemez."""
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    response = client.post(
        "/api/auth/register",
        json={
            "username": "sahte.admin", "full_name": "Sahte", "email": "s@x.tr",
            "password": "sifre123", "site_id": site_id,
            "requested_role": "SUPER_ADMIN",
        },
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Onay akışı
# ---------------------------------------------------------------------------

def test_site_admin_approves_own_site_user(api, ceyhan_admin, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "PIBM")
    _register(client, "ceyhan.yeni", site_id)

    pending = client.get("/api/auth/users?status=PENDING", headers=ceyhan_admin).json()
    target = next(u for u in pending if u["username"] == "ceyhan.yeni")

    response = client.post(
        f"/api/auth/users/{target['id']}/review",
        headers=ceyhan_admin,
        json={"approve": True},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ACTIVE"

    # Artık giriş yapabilmeli.
    assert client.post(
        "/api/auth/token", data={"username": "ceyhan.yeni", "password": "sifre123"}
    ).status_code == 200


def test_site_admin_cannot_approve_another_sites_user(api, lng_admin, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "PIBM")
    _register(client, "ceyhan.baskasi", site_id)

    all_pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    target = next(u for u in all_pending if u["username"] == "ceyhan.baskasi")

    response = client.post(
        f"/api/auth/users/{target['id']}/review",
        headers=lng_admin,
        json={"approve": True},
    )
    assert response.status_code == 403


def test_site_admin_cannot_approve_another_admin(api, ceyhan_admin, super_admin):
    """Yerleşke yöneticisi kayıtlarını yalnızca sistem yöneticisi onaylar —
    aksi halde bir yönetici kendi yerine başkasını atayabilirdi."""
    client, _ = api
    site_id = _site_id(client, super_admin, "PIBM")
    _register(client, "ceyhan.admin2", site_id, role="SITE_ADMIN")

    all_pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    target = next(u for u in all_pending if u["username"] == "ceyhan.admin2")

    response = client.post(
        f"/api/auth/users/{target['id']}/review",
        headers=ceyhan_admin,
        json={"approve": True},
    )
    assert response.status_code == 403
    assert "sistem yöneticisi" in response.json()["detail"].lower()


def test_super_admin_approves_site_admin(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "TRAKYA")
    pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    target = next(u for u in pending if u["username"] == "trakya.admin")

    response = client.post(
        f"/api/auth/users/{target['id']}/review",
        headers=super_admin,
        json={"approve": True},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ACTIVE"
    assert response.json()["reviewed_by"] == "admin"


def test_rejected_user_cannot_login(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    _register(client, "reddedilecek", site_id)

    pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    target = next(u for u in pending if u["username"] == "reddedilecek")

    client.post(
        f"/api/auth/users/{target['id']}/review",
        headers=super_admin,
        json={"approve": False, "note": "Birim kaydı doğrulanamadı."},
    )

    response = client.post(
        "/api/auth/token", data={"username": "reddedilecek", "password": "sifre123"}
    )
    assert response.status_code == 403
    assert "reddedil" in response.json()["detail"].lower()


def test_already_reviewed_user_cannot_be_reviewed_again(api, super_admin):
    client, _ = api
    pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    target = pending[0]

    first = client.post(
        f"/api/auth/users/{target['id']}/review", headers=super_admin, json={"approve": True}
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/auth/users/{target['id']}/review", headers=super_admin, json={"approve": False}
    )
    assert second.status_code == 409


def test_approval_can_downgrade_requested_role(api, super_admin):
    """Yönetici talebiyle kaydolan biri, kullanıcı olarak onaylanabilmeli."""
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    _register(client, "iddiali", site_id, role="SITE_ADMIN")

    pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    target = next(u for u in pending if u["username"] == "iddiali")

    response = client.post(
        f"/api/auth/users/{target['id']}/review",
        headers=super_admin,
        json={"approve": True, "override_role": "USER"},
    )
    assert response.status_code == 200
    assert response.json()["role"] == "USER"


def test_site_admin_only_lists_own_site_pending_users(api, ceyhan_admin, super_admin):
    client, _ = api
    ceyhan_id = _site_id(client, super_admin, "PIBM")
    ege_id = _site_id(client, super_admin, "EGE")

    _register(client, "ceyhanli", ceyhan_id)
    _register(client, "egeli", ege_id)

    listed = client.get("/api/auth/users", headers=ceyhan_admin).json()
    usernames = {u["username"] for u in listed}

    assert "ceyhanli" in usernames
    assert "egeli" not in usernames


def test_plain_user_cannot_list_registrations(api, ceyhan_user):
    client, _ = api
    assert client.get("/api/auth/users", headers=ceyhan_user).status_code == 403


# ---------------------------------------------------------------------------
# Genel Özet kapsamı
# ---------------------------------------------------------------------------

def test_overview_is_scoped_to_own_site_for_site_admin(api, ceyhan_admin, super_admin):
    """Genel Özet yerleşke filtresi almadığı için kapsamı kendisi daraltmalı.

    Aksi halde yerleşke yöneticisi, kurumun tamamının stok değerini ve
    yerleşke kırılımını görürdü — diğer uç noktalarda 403 ile engellenen
    bilginin aynısı buradan sızardı.
    """
    client, _ = api

    scoped = client.get("/api/analysis/overview", headers=ceyhan_admin).json()
    everything = client.get("/api/analysis/overview", headers=super_admin).json()

    assert len(scoped["sites"]) == 1
    assert scoped["sites"][0]["site_code"] == "PIBM"
    assert len(everything["sites"]) == 18

    # KPI de daraltılmış olmalı; yalnızca liste kırpılmış olsaydı toplam
    # stok değeri hâlâ kurum genelini gösterirdi.
    assert scoped["kpi"]["site_count"] == 1
    assert scoped["kpi"]["total_stock_value_try"] < everything["kpi"]["total_stock_value_try"]


def test_overview_open_orders_are_scoped(api, ceyhan_admin, super_admin):
    client, _ = api

    scoped = client.get("/api/analysis/overview", headers=ceyhan_admin).json()
    everything = client.get("/api/analysis/overview", headers=super_admin).json()

    assert scoped["open_order_count"] <= everything["open_order_count"]
    assert scoped["total_open_order_value_try"] <= everything["total_open_order_value_try"]


def test_plain_user_overview_is_own_site_only(api, ceyhan_user):
    client, _ = api
    data = client.get("/api/analysis/overview", headers=ceyhan_user).json()

    assert [s["site_code"] for s in data["sites"]] == ["PIBM"]


# ---------------------------------------------------------------------------
# Kayıt formunun açık yerleşke listesi
# ---------------------------------------------------------------------------

def test_registration_site_list_is_public(api):
    """Kayıt formu, oturum açmadan yerleşke seçebilmeli."""
    client, _ = api
    response = client.get("/api/auth/sites")

    assert response.status_code == 200
    sites = response.json()
    assert len(sites) == 18
    assert {"id", "code", "name", "depth", "site_type_label"} <= set(sites[0])


def test_public_site_list_matches_authenticated_one(api, super_admin):
    """İki uç nokta aynı yapıyı üretmeli — ortak dönüşüm kullanılıyor."""
    client, _ = api

    public = client.get("/api/auth/sites").json()
    private = client.get("/api/sites", headers=super_admin).json()

    assert public == private


# ---------------------------------------------------------------------------
# Bildirim sayaçları (navigasyon rozetleri)
# ---------------------------------------------------------------------------

def test_notification_counts_match_the_pages_they_link_to(api, super_admin):
    """Rozetteki sayı, tıklanınca açılan sayfadaki satır sayısıyla aynı olmalı.

    Bu testin asıl amacı ayrışmayı yakalamak: rozet "3 bekleyen kayıt"
    derken sayfada 2 kayıt görünürse kullanıcı hangisine güveneceğini
    bilemez ve tıkladığı rozet onu yanlış yere götürür.
    """
    client, _ = api
    counts = client.get("/api/notifications", headers=super_admin).json()

    pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    assert counts["pending_users"] == len(pending)

    unanswered = [
        t
        for t in client.get("/api/tickets", headers=super_admin).json()
        if t["first_response_at"] is None and t["status"] in {"OPEN", "IN_REVIEW"}
    ]
    assert counts["unanswered_tickets"] == len(unanswered)

    suggested = client.get("/api/orders?status=SUGGESTED", headers=super_admin).json()
    assert counts["orders_awaiting_action"] == len(suggested)


def test_notification_total_is_the_sum_of_its_parts(api, super_admin):
    client, _ = api
    c = client.get("/api/notifications", headers=super_admin).json()

    assert c["total"] == (
        c["unanswered_tickets"] + c["orders_awaiting_action"] + c["pending_users"]
    )


def test_notification_counts_are_site_scoped(api, ceyhan_admin, super_admin):
    """Yerleşke yöneticisinin rozeti kendi biriminden fazlasını saymamalı."""
    client, _ = api

    scoped = client.get("/api/notifications", headers=ceyhan_admin).json()
    everything = client.get("/api/notifications", headers=super_admin).json()

    assert scoped["unanswered_tickets"] <= everything["unanswered_tickets"]
    assert scoped["orders_awaiting_action"] <= everything["orders_awaiting_action"]
    assert scoped["pending_users"] <= everything["pending_users"]

    # Kapsam gerçekten daraltıyor mu? Başka bir yerleşkede (LNG) yanıtsız
    # talep var; Ceyhan yöneticisi bunu saymamalı.
    scoped_tickets = client.get("/api/tickets", headers=ceyhan_admin).json()
    assert all(t["site_code"] == "PIBM" for t in scoped_tickets)


def test_site_admin_does_not_count_other_sites_pending_users(api, ceyhan_admin, super_admin):
    client, _ = api
    ege_id = _site_id(client, super_admin, "EGE")
    ceyhan_id = _site_id(client, super_admin, "PIBM")

    before = client.get("/api/notifications", headers=ceyhan_admin).json()["pending_users"]

    _register(client, "egeli.yeni", ege_id)
    after_other = client.get("/api/notifications", headers=ceyhan_admin).json()["pending_users"]
    assert after_other == before, "başka yerleşkenin kaydı rozete yansımamalı"

    _register(client, "ceyhanli.yeni", ceyhan_id)
    after_own = client.get("/api/notifications", headers=ceyhan_admin).json()["pending_users"]
    assert after_own == before + 1


def test_plain_user_has_no_pending_work_counters(api, ceyhan_user):
    """Saha kullanıcısının eylem kuyruğu yok; 403 değil sıfır dönmeli."""
    client, _ = api
    response = client.get("/api/notifications", headers=ceyhan_user)

    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_approving_a_user_drops_the_badge_count(api, super_admin):
    client, _ = api
    before = client.get("/api/notifications", headers=super_admin).json()["pending_users"]

    pending = client.get("/api/auth/users?status=PENDING", headers=super_admin).json()
    target = pending[0]
    client.post(
        f"/api/auth/users/{target['id']}/review",
        headers=super_admin,
        json={"approve": True},
    )

    after = client.get("/api/notifications", headers=super_admin).json()["pending_users"]
    assert after == before - 1


def test_placed_orders_are_not_counted_as_awaiting_action(api, super_admin):
    """Tedarikçide bekleyen sipariş rozette sayılmamalı.

    Rozet "senden bir eylem bekleniyor" demektir. VERİLDİ durumundaki bir
    sipariş sayılsaydı rozet sürekli yanar, kullanıcı da onu görmezden
    gelmeye başlardı.
    """
    client, _ = api
    client.post("/api/orders/generate", headers=super_admin, json={})

    suggested = client.get("/api/orders?status=SUGGESTED", headers=super_admin).json()
    assert suggested, "test için en az bir öneri gerekiyor"

    before = client.get("/api/notifications", headers=super_admin).json()[
        "orders_awaiting_action"
    ]

    client.post(
        f"/api/orders/{suggested[0]['id']}/transition",
        headers=super_admin,
        json={"to_status": "PLACED"},
    )

    after = client.get("/api/notifications", headers=super_admin).json()[
        "orders_awaiting_action"
    ]
    assert after == before - 1
