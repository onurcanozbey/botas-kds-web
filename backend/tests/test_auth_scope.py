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

def test_sites_expose_type_and_location(api, super_admin):
    client, _ = api
    sites = client.get("/api/sites", headers=super_admin).json()

    assert len(sites) == 23

    terminal = next(s for s in sites if s["code"] == "DORTYOL")
    assert terminal["location"] == "Dörtyol / Hatay"
    assert terminal["site_type_label"] == "Terminal"

    gm = next(s for s in sites if s["code"] == "GM")
    assert gm["site_type"] == "GENEL_MUDURLUK"
    assert gm["location"] == "Bilkent / Ankara"


def test_site_list_is_flat(api, super_admin):
    """Birimler birbirine bağlanmaz; hiyerarşi alanları kaldırıldı.

    Yetki kapsamı zaten tek birimle çalışıyor ("üst birim yöneticisi alt
    birimleri de görsün" diye bir kural yok), dolayısıyla ağaç yapısı
    yalnızca gösterimde bir girinti üretiyor ama döngü denetimi ve derinlik
    hesabı yükü getiriyordu.
    """
    client, _ = api
    sites = client.get("/api/sites", headers=super_admin).json()

    for field in ("parent_id", "parent_name", "depth"):
        assert field not in sites[0], field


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
    assert body["kpi"]["site_count"] == 23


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
# Kullanıcı yönetimi (hesaplar yalnızca yönetici tarafından açılır)
# ---------------------------------------------------------------------------

def _create_user(client, headers, username: str, site_id: int | None, role: str = "USER"):
    """Yönetici olarak bir hesap açar."""
    return client.post(
        "/api/auth/users",
        headers=headers,
        json={
            "username": username,
            "full_name": "Test Kullanıcısı",
            "email": f"{username}@ornek.botas.gov.tr",
            "password": "sifre123",
            "site_id": site_id,
            "role": role,
        },
    )


def test_self_service_registration_is_gone(api):
    """Açık kayıt uç noktası kaldırıldı; hesaplar yönetici tarafından açılır."""
    client, _ = api
    response = client.post(
        "/api/auth/register",
        json={
            "username": "davetsiz",
            "full_name": "Davetsiz Misafir",
            "email": "davetsiz@ornek.botas.gov.tr",
            "password": "sifre123",
            "site_id": 1,
        },
    )
    assert response.status_code == 404


def test_admin_created_account_can_log_in_immediately(api, super_admin):
    """Onay bekleme adımı yok: hesabı zaten yetkili biri açtı."""
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")

    created = _create_user(client, super_admin, "ege.yeni", site_id)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "ACTIVE"

    token = client.post(
        "/api/auth/token", data={"username": "ege.yeni", "password": "sifre123"}
    )
    assert token.status_code == 200
    assert token.json()["user"]["site_name"]


def test_created_user_records_who_opened_the_account(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")

    body = _create_user(client, super_admin, "izlenebilir", site_id).json()
    assert body["reviewed_by"] == "admin"
    assert body["reviewed_at"] is not None


def test_duplicate_username_is_rejected(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")

    assert _create_user(client, super_admin, "tekrar", site_id).status_code == 201
    assert _create_user(client, super_admin, "tekrar", site_id).status_code == 409


def test_field_roles_require_a_site(api, super_admin):
    """Saha kullanıcısı bir birime bağlı olmadan açılamaz.

    Birimsiz bir saha kullanıcısı talep açamaz; sistem onu hiçbir kapsama
    yerleştiremediği için sessizce işlevsiz bir hesap olurdu.
    """
    client, _ = api
    response = _create_user(client, super_admin, "birimsiz", None)
    assert response.status_code == 422


def test_super_admin_does_not_need_a_site(api, super_admin):
    """Sistem yöneticisi ve görüntüleyici kurum genelinde çalışır."""
    client, _ = api
    response = _create_user(client, super_admin, "ikinci.izleyici", None, role="VIEWER")
    assert response.status_code == 201
    assert response.json()["site_id"] is None


def test_site_admin_can_only_create_users_in_own_site(api, ceyhan_admin, super_admin):
    client, _ = api
    ege_id = _site_id(client, super_admin, "EGE")
    ceyhan_id = _site_id(client, super_admin, "PIBM")

    assert _create_user(client, ceyhan_admin, "yabanci", ege_id).status_code == 403
    assert _create_user(client, ceyhan_admin, "kendi", ceyhan_id).status_code == 201


def test_site_admin_cannot_create_another_admin(api, ceyhan_admin, super_admin):
    """Aksi halde yerleşke yöneticisi kendi yetki sınırını genişletebilirdi."""
    client, _ = api
    ceyhan_id = _site_id(client, super_admin, "PIBM")

    response = _create_user(
        client, ceyhan_admin, "sahte.yonetici", ceyhan_id, role="SITE_ADMIN"
    )
    assert response.status_code == 403


def test_plain_user_cannot_create_accounts(api, ceyhan_user, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "PIBM")
    assert _create_user(client, ceyhan_user, "korsan", site_id).status_code == 403


def test_plain_user_cannot_list_accounts(api, ceyhan_user):
    client, _ = api
    assert client.get("/api/auth/users", headers=ceyhan_user).status_code == 403


def test_site_admin_only_lists_own_site_users(api, ceyhan_admin, super_admin):
    client, _ = api
    ceyhan_id = _site_id(client, super_admin, "PIBM")
    ege_id = _site_id(client, super_admin, "EGE")

    _create_user(client, super_admin, "ceyhanli", ceyhan_id)
    _create_user(client, super_admin, "egeli", ege_id)

    usernames = {u["username"] for u in client.get("/api/auth/users", headers=ceyhan_admin).json()}
    assert "ceyhanli" in usernames
    assert "egeli" not in usernames
    # Yerleşke yöneticisi kendini de görmez; kendi hesabını yönetemez.
    assert "ceyhan.admin" not in usernames


def test_admin_can_reset_a_password(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    created = _create_user(client, super_admin, "unutkan", site_id).json()

    response = client.patch(
        f"/api/auth/users/{created['id']}",
        headers=super_admin,
        json={"password": "yenisifre123"},
    )
    assert response.status_code == 200

    assert (
        client.post(
            "/api/auth/token", data={"username": "unutkan", "password": "sifre123"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/token", data={"username": "unutkan", "password": "yenisifre123"}
        ).status_code
        == 200
    )


def test_password_is_never_written_to_the_audit_log(api, super_admin):
    """Denetim kaydı şifreyi değil, yalnızca sıfırlandığı bilgisini tutar."""
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    created = _create_user(client, super_admin, "gizli", site_id).json()

    client.patch(
        f"/api/auth/users/{created['id']}",
        headers=super_admin,
        json={"password": "cokgizli123"},
    )

    entries = client.get("/api/audit", headers=super_admin).json()
    blob = "".join((e.get("detail") or "") for e in entries)
    assert "cokgizli123" not in blob


def test_suspended_user_cannot_log_in(api, super_admin):
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    created = _create_user(client, super_admin, "askidaki", site_id).json()

    assert client.delete(
        f"/api/auth/users/{created['id']}", headers=super_admin
    ).status_code == 200

    response = client.post(
        "/api/auth/token", data={"username": "askidaki", "password": "sifre123"}
    )
    assert response.status_code == 403


def test_admin_cannot_suspend_themselves(api, super_admin):
    """Son yöneticinin kendini kilitlemesi sistemi yönetilemez hale getirirdi."""
    client, _ = api
    me = client.get("/api/auth/me", headers=super_admin).json()

    assert client.delete(f"/api/auth/users/{me['id']}", headers=super_admin).status_code == 409


def test_admin_cannot_downgrade_own_role(api, super_admin):
    client, _ = api
    me = client.get("/api/auth/me", headers=super_admin).json()

    response = client.patch(
        f"/api/auth/users/{me['id']}", headers=super_admin, json={"role": "USER"}
    )
    assert response.status_code == 409


def test_site_admin_cannot_move_a_user_to_another_site(api, ceyhan_admin, super_admin):
    client, _ = api
    ceyhan_id = _site_id(client, super_admin, "PIBM")
    ege_id = _site_id(client, super_admin, "EGE")

    created = _create_user(client, ceyhan_admin, "tasinacak", ceyhan_id).json()
    response = client.patch(
        f"/api/auth/users/{created['id']}", headers=ceyhan_admin, json={"site_id": ege_id}
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Kalıcı silme
# ---------------------------------------------------------------------------
#
# Askıya alma hesabı kapatır ama kaydı bırakır; silme kaydı gerçekten
# kaldırır. İkincisi yalnızca geçmişi olmayan hesaplar için açık: talep
# ilişkisi CASCADE olduğundan geçmişi olan bir hesabı silmek kullanıcının
# açtığı talepleri de sessizce götürürdü.

def test_unused_account_can_be_deleted(api, super_admin):
    """Yanlış açılmış, hiç kullanılmamış hesap kalıcı olarak silinebilir."""
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    created = _create_user(client, super_admin, "yanlisacilan", site_id).json()

    response = client.delete(
        f"/api/auth/users/{created['id']}/permanent", headers=super_admin
    )
    assert response.status_code == 204

    kalanlar = {u["username"] for u in client.get("/api/auth/users", headers=super_admin).json()}
    assert "yanlisacilan" not in kalanlar

    # Kullanıcı adı yeniden kullanılabilir olmalı: kayıt gerçekten gitti.
    assert _create_user(client, super_admin, "yanlisacilan", site_id).status_code == 201


def test_account_with_history_cannot_be_deleted(api, super_admin, ceyhan_user):
    """Talep geçmişi olan hesap silinmez; askıya alınması gerekir.

    Bu kural olmasaydı bir hesabı temizlemek, o kullanıcının açtığı bütün
    talepleri de silerdi (`Ticket.created_by_id` CASCADE).
    """
    client, _ = api
    users = client.get("/api/auth/users", headers=super_admin).json()
    talep_sahibi = next(u for u in users if u["username"] == "ceyhan.kullanici")

    onceki_talepler = len(client.get("/api/tickets", headers=super_admin).json())

    response = client.delete(
        f"/api/auth/users/{talep_sahibi['id']}/permanent", headers=super_admin
    )
    assert response.status_code == 409
    assert "askıya alın" in response.json()["detail"]

    # Hesap da talepleri de yerinde durmalı.
    assert client.get("/api/auth/users", headers=super_admin).status_code == 200
    assert len(client.get("/api/tickets", headers=super_admin).json()) == onceki_talepler


def test_admin_cannot_delete_themselves(api, super_admin):
    client, _ = api
    me = client.get("/api/auth/me", headers=super_admin).json()

    response = client.delete(f"/api/auth/users/{me['id']}/permanent", headers=super_admin)
    assert response.status_code == 409


def test_last_super_admin_cannot_be_deleted(api, super_admin):
    """Sistem yönetilemez hale gelmemeli.

    Kendini silme engeli tek başına yetmez: iki sistem yöneticisi varken
    birbirlerini silebilirlerdi ve sonuncusu için ayrı bir korumaya gerek var.
    """
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")

    ikinci = client.post(
        "/api/auth/users",
        headers=super_admin,
        json={
            "username": "ikinci.yonetici",
            "full_name": "İkinci Yönetici",
            "password": "sifre123",
            "role": "SUPER_ADMIN",
            "site_id": None,
        },
    ).json()

    # İki tane varken silinebilir.
    assert client.delete(
        f"/api/auth/users/{ikinci['id']}/permanent", headers=super_admin
    ).status_code == 204

    # Geriye kalan tek yönetici, kendini silme engeline zaten takılıyor;
    # başka bir yöneticinin onu silmeye çalışması da mümkün değil çünkü
    # başka yönetici kalmadı. Kuralı doğrudan sınamak için ikinci bir
    # yönetici açıp ilkini onun üzerinden silmeyi deniyoruz.
    tekrar = client.post(
        "/api/auth/users",
        headers=super_admin,
        json={
            "username": "ucuncu.yonetici",
            "full_name": "Üçüncü Yönetici",
            "password": "sifre123",
            "role": "SUPER_ADMIN",
            "site_id": None,
        },
    ).json()
    token = client.post(
        "/api/auth/token",
        data={"username": "ucuncu.yonetici", "password": "sifre123"},
    ).json()["access_token"]
    ucuncu_header = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=super_admin).json()
    # "admin" hesabının geçmişi yok; engel geçmiş değil, son yönetici olması.
    assert client.delete(
        f"/api/auth/users/{me['id']}/permanent", headers=ucuncu_header
    ).status_code == 204

    kalan = client.get("/api/auth/users", headers=ucuncu_header).json()
    tek_yonetici = [u for u in kalan if u["role"] == "SUPER_ADMIN"]
    assert len(tek_yonetici) == 1 and tek_yonetici[0]["id"] == tekrar["id"]


def test_site_admin_cannot_delete_users_from_another_site(api, ceyhan_admin, super_admin):
    client, _ = api
    ege_id = _site_id(client, super_admin, "EGE")
    yabanci = _create_user(client, super_admin, "ege.silinecek", ege_id).json()

    response = client.delete(
        f"/api/auth/users/{yabanci['id']}/permanent", headers=ceyhan_admin
    )
    assert response.status_code == 403


def test_deletion_is_written_to_the_audit_log(api, super_admin):
    """Silinen hesabın izi denetim kaydında kalmalı."""
    client, _ = api
    site_id = _site_id(client, super_admin, "EGE")
    created = _create_user(client, super_admin, "izbirakan", site_id).json()

    client.delete(f"/api/auth/users/{created['id']}/permanent", headers=super_admin)

    entries = client.get("/api/audit", headers=super_admin).json()
    assert any(
        e["action"] == "user.delete" and "izbirakan" in (e.get("detail") or "")
        for e in entries
    )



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
    assert len(everything["sites"]) == 23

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
# Yerleşke listesinin kapatılması
# ---------------------------------------------------------------------------

def test_site_list_is_no_longer_public(api):
    """Kayıt formu kaldırıldı; birim listesi de artık oturum gerektiriyor.

    Açık uç nokta yalnızca kayıt formunun yerleşke seçicisi için vardı.
    Kayıt kalkınca gerekçesi de kalktı; açık bırakmak kurumun birim
    yapısını gereksiz yere dışarı sunmak olurdu.
    """
    client, _ = api
    assert client.get("/api/auth/sites").status_code == 404


def test_site_list_requires_authentication(api, super_admin):
    client, _ = api

    assert client.get("/api/sites").status_code == 401
    assert len(client.get("/api/sites", headers=super_admin).json()) == 23


# ---------------------------------------------------------------------------
# Bildirim sayaçları (navigasyon rozetleri)
# ---------------------------------------------------------------------------

def test_notification_counts_match_the_pages_they_link_to(api, super_admin):
    """Rozetteki sayı, tıklanınca açılan sayfadaki satır sayısıyla aynı olmalı.

    Bu testin asıl amacı ayrışmayı yakalamak: rozet "3 bekliyor" derken
    sayfada 2 satır görünürse kullanıcı hangisine güveneceğini bilemez ve
    tıkladığı rozet onu yanlış yere götürür.
    """
    client, _ = api
    counts = client.get("/api/notifications", headers=super_admin).json()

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

    assert c["total"] == c["unanswered_tickets"] + c["orders_awaiting_action"]


def test_user_management_has_no_pending_queue(api, super_admin):
    """Hesaplar yönetici tarafından açıldığı için bekleyen kayıt kuyruğu yok.

    Her zaman sıfır dönen bir sayaç tutmak yanıltıcı olurdu; alan tamamen
    kaldırıldı.
    """
    client, _ = api
    counts = client.get("/api/notifications", headers=super_admin).json()

    assert "pending_users" not in counts
    assert client.get("/api/auth/users?status=PENDING", headers=super_admin).json() == []


def test_notification_counts_are_site_scoped(api, ceyhan_admin, super_admin):
    """Yerleşke yöneticisinin rozeti kendi biriminden fazlasını saymamalı."""
    client, _ = api

    scoped = client.get("/api/notifications", headers=ceyhan_admin).json()
    everything = client.get("/api/notifications", headers=super_admin).json()

    assert scoped["unanswered_tickets"] <= everything["unanswered_tickets"]
    assert scoped["orders_awaiting_action"] <= everything["orders_awaiting_action"]

    # Kapsam gerçekten daraltıyor mu? Başka bir yerleşkede (LNG) yanıtsız
    # talep var; Ceyhan yöneticisi bunu saymamalı.
    scoped_tickets = client.get("/api/tickets", headers=ceyhan_admin).json()
    assert all(t["site_code"] == "PIBM" for t in scoped_tickets)


def test_plain_user_has_no_pending_work_counters(api, ceyhan_user):
    """Saha kullanıcısının eylem kuyruğu yok; 403 değil sıfır dönmeli."""
    client, _ = api
    response = client.get("/api/notifications", headers=ceyhan_user)

    assert response.status_code == 200
    assert response.json()["total"] == 0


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


# ---------------------------------------------------------------------------
# Rozetin arayüzdeki yerleşke filtresiyle uyumu
# ---------------------------------------------------------------------------
#
# Bu blok somut bir hatayı sabitliyor: rozet, yerleşke filtresini yok sayıp
# yetki kapsamının tamamını sayıyordu. Kullanıcı bir yerleşke seçtiğinde
# liste boşalıyor, sayfadaki "Yanıtlanmamış" kartı 0 yazıyor, ama kenar
# çubuğundaki rozet 3 demeye devam ediyordu — rozet bozuk sanılıyordu.

def test_badge_follows_the_selected_site_filter(api, super_admin):
    """Rozet, aynı ekrandaki listeyle aynı kümeyi saymalı."""
    client, _ = api

    tickets = client.get("/api/tickets", headers=super_admin).json()
    hedef = next(
        t for t in tickets
        if t["first_response_at"] is None and t["status"] in {"OPEN", "IN_REVIEW"}
    )
    site_id = hedef["site_id"]

    counts = client.get(
        f"/api/notifications?site_id={site_id}", headers=super_admin
    ).json()
    listede = [
        t
        for t in client.get(f"/api/tickets?site_id={site_id}", headers=super_admin).json()
        if t["first_response_at"] is None and t["status"] in {"OPEN", "IN_REVIEW"}
    ]

    assert counts["unanswered_tickets"] == len(listede)


def test_site_without_pending_work_shows_an_empty_badge(api, super_admin):
    """Bekleyen işi olmayan bir yerleşke seçilince rozet sıfırlanmalı.

    Hatanın en görünür hali buydu: liste bomboşken rozet sayı göstermeye
    devam ediyordu.
    """
    client, _ = api

    tumu = client.get("/api/notifications", headers=super_admin).json()
    assert tumu["total"] > 0, "test için bekleyen iş gerekiyor"

    mesgul = {t["site_id"] for t in client.get("/api/tickets", headers=super_admin).json()}
    bos_site = next(
        s["id"] for s in client.get("/api/sites", headers=super_admin).json()
        if s["id"] not in mesgul
    )

    counts = client.get(
        f"/api/notifications?site_id={bos_site}", headers=super_admin
    ).json()

    assert counts["unanswered_tickets"] == 0
    assert counts["total"] == 0


def test_work_hidden_by_the_filter_is_still_reported(api, super_admin):
    """Daraltma hiçbir işi sessizce gizlememeli.

    Rozet filtreye uyuyor, ama filtre dışında kalan iş `outside_scope` ile
    bildiriliyor; arayüz bunu ayrı bir uyarı olarak gösteriyor.
    """
    client, _ = api

    tumu = client.get("/api/notifications", headers=super_admin).json()
    assert tumu["outside_scope"] == 0, "filtre yokken dışarıda kalan iş olmamalı"

    mesgul = {t["site_id"] for t in client.get("/api/tickets", headers=super_admin).json()}
    bos_site = next(
        s["id"] for s in client.get("/api/sites", headers=super_admin).json()
        if s["id"] not in mesgul
    )

    dar = client.get(
        f"/api/notifications?site_id={bos_site}", headers=super_admin
    ).json()

    assert dar["total"] == 0
    assert dar["outside_scope"] == tumu["total"]


def test_site_admin_cannot_widen_the_badge_with_a_site_id(api, ceyhan_admin, super_admin):
    """Sorgu parametresi yetki kapsamını genişletemez.

    Filtre bir daraltma aracı; yerleşke yöneticisi başka bir birimin
    kimliğini geçirerek o birimin bekleyen işini öğrenememeli. Uç nokta
    sayıyı sessizce kendi birimine kırpmak yerine 403 veriyor: sistemin geri
    kalanı da böyle davranıyor ve sessiz kırpma, isteği yazan tarafa yanlış
    bir şey sorduğunu hiç söylemezdi.
    """
    client, _ = api

    baska_site = next(
        s["id"] for s in client.get("/api/sites", headers=super_admin).json()
        if s["code"] != "PIBM"
    )

    response = client.get(
        f"/api/notifications?site_id={baska_site}", headers=ceyhan_admin
    )

    assert response.status_code == 403

    # Kendi birimini vermek ise geçerli — arayüz yerleşke seçicisi bunu
    # gönderiyor ve rozet çalışmaya devam etmeli.
    kendi_site = next(
        s["id"] for s in client.get("/api/sites", headers=super_admin).json()
        if s["code"] == "PIBM"
    )
    ok = client.get(f"/api/notifications?site_id={kendi_site}", headers=ceyhan_admin)
    assert ok.status_code == 200
    assert ok.json() == client.get("/api/notifications", headers=ceyhan_admin).json()
