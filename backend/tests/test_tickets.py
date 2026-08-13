"""
Faz 10 — Talep (ticket) sistemi testleri
==========================================

İki ana soru:
  1. Kullanıcı kendi yerleşkesi/talebi dışına çıkabiliyor mu?
  2. Yöneticinin iki yanıt yolu (sipariş üret / gerekçeyle kapat) doğru
     çalışıyor mu?
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.enums import TicketStatus
from app.core.ticket_workflow import (
    InvalidTicketTransitionError,
    allowed_next,
    can_transition,
    transition,
)
from app.db.base import Base
from app.db.models import Order, Ticket
from app.db.seed import seed_database
from app.main import app


# ---------------------------------------------------------------------------
# Saf durum makinesi (HTTP'siz)
# ---------------------------------------------------------------------------

def test_open_ticket_can_go_to_any_resolution():
    for target in ("IN_REVIEW", "ORDERED", "RESOLVED", "REJECTED"):
        assert can_transition("OPEN", target)


def test_closed_ticket_is_terminal():
    assert allowed_next("CLOSED") == []
    with pytest.raises(InvalidTicketTransitionError, match="yeniden açılamaz"):
        transition("CLOSED", "OPEN")


def test_cannot_reopen_from_resolved():
    with pytest.raises(InvalidTicketTransitionError, match="geçirilemez"):
        transition("RESOLVED", "IN_REVIEW")


def test_same_status_is_rejected():
    with pytest.raises(InvalidTicketTransitionError, match="zaten"):
        transition("OPEN", "OPEN")


def test_rejection_requires_a_reason():
    """'Hayır' demek gerekçe ister; kullanıcı kararın nedenini görmeli."""
    with pytest.raises(InvalidTicketTransitionError, match="açıklama"):
        transition("OPEN", "REJECTED")
    with pytest.raises(InvalidTicketTransitionError, match="açıklama"):
        transition("OPEN", "RESOLVED", note="   ")

    effect = transition("OPEN", "REJECTED", note="Bütçe onayı yok.")
    assert effect.is_resolution is True


def test_ordering_does_not_require_a_note():
    """Sipariş oluşturmak zaten bir cevaptır; ayrıca gerekçe istenmez."""
    effect = transition("OPEN", "ORDERED")
    assert effect.requires_order is True
    assert effect.is_resolution is True


# ---------------------------------------------------------------------------
# HTTP testleri
# ---------------------------------------------------------------------------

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


def _login(client, username: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/auth/token", data={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def super_admin(api):
    return _login(api[0], "admin", "admin123")


@pytest.fixture()
def ceyhan_admin(api):
    return _login(api[0], "ceyhan.admin", "admin123")


@pytest.fixture()
def lng_admin(api):
    return _login(api[0], "lng.admin", "admin123")


@pytest.fixture()
def ceyhan_user(api):
    return _login(api[0], "ceyhan.kullanici", "kullanici123")


@pytest.fixture()
def lng_user(api):
    return _login(api[0], "lng.kullanici", "kullanici123")


def _catalog_id(client, headers, code: str) -> int:
    items = client.get("/api/catalog", headers=headers).json()
    return next(i["id"] for i in items if i["code"] == code)


def _open_ticket(client, headers, **overrides) -> dict:
    payload = {
        "title": "Test talebi — malzeme ihtiyacı",
        "ticket_type": "STOCK_SHORTAGE",
        "urgency": "NORMAL",
        "description": "Test açıklaması",
        "item_description": "Serbest metin kalem",
        "quantity_requested": 10,
    }
    payload.update(overrides)
    response = client.post("/api/tickets", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


# --- Oluşturma -------------------------------------------------------------

def test_user_creates_ticket_in_own_site(api, ceyhan_user):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    assert ticket["site_code"] == "PIBM"
    assert ticket["status"] == "OPEN"
    assert ticket["status_label"] == "Açık"
    assert ticket["created_by_username"] == "ceyhan.kullanici"
    assert set(ticket["allowed_transitions"]) == {
        "IN_REVIEW", "ORDERED", "RESOLVED", "REJECTED"
    }


def test_ticket_site_comes_from_session_not_payload(api, ceyhan_user):
    """İstemci yerleşke gönderemez; kapsam aşımı denemesi mümkün olmamalı."""
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user, site_id=5)  # yok sayılmalı
    assert ticket["site_code"] == "PIBM"


def test_ticket_requires_item_or_description(api, ceyhan_user):
    client, _ = api
    response = client.post(
        "/api/tickets",
        headers=ceyhan_user,
        json={"title": "Eksik bilgili talep", "urgency": "NORMAL"},
    )
    assert response.status_code == 422
    assert "kalem" in response.json()["detail"].lower()


def test_ticket_can_be_linked_to_catalog_item(api, ceyhan_user, super_admin):
    client, _ = api
    catalog_id = _catalog_id(client, super_admin, "Baret")

    ticket = _open_ticket(
        client, ceyhan_user, catalog_id=catalog_id, item_description=None
    )
    assert ticket["item_code"] == "Baret"
    assert ticket["item_name"] == "Baret"


# --- Görünürlük kapsamı ----------------------------------------------------

def test_user_sees_only_own_tickets(api, ceyhan_user, lng_user):
    client, _ = api
    _open_ticket(client, ceyhan_user, title="Ceyhan kullanıcısının talebi")
    _open_ticket(client, lng_user, title="LNG kullanıcısının talebi")

    mine = client.get("/api/tickets", headers=ceyhan_user).json()
    titles = {t["title"] for t in mine}

    assert "Ceyhan kullanıcısının talebi" in titles
    assert "LNG kullanıcısının talebi" not in titles
    assert all(t["created_by_username"] == "ceyhan.kullanici" for t in mine)


def test_site_admin_sees_all_tickets_of_own_site(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    _open_ticket(client, ceyhan_user, title="Sahadan gelen talep")

    listed = client.get("/api/tickets", headers=ceyhan_admin).json()
    assert any(t["title"] == "Sahadan gelen talep" for t in listed)
    assert {t["site_code"] for t in listed} == {"PIBM"}


def test_site_admin_cannot_see_other_sites_tickets(api, lng_user, ceyhan_admin):
    client, _ = api
    _open_ticket(client, lng_user, title="LNG özel talebi")

    listed = client.get("/api/tickets", headers=ceyhan_admin).json()
    assert all(t["title"] != "LNG özel talebi" for t in listed)


def test_user_cannot_open_another_users_ticket(api, ceyhan_user, lng_user):
    client, _ = api
    foreign = _open_ticket(client, lng_user, title="Başkasının talebi")

    response = client.get(f"/api/tickets/{foreign['id']}", headers=ceyhan_user)
    assert response.status_code == 403


def test_super_admin_sees_every_site(api, ceyhan_user, lng_user, super_admin):
    client, _ = api
    _open_ticket(client, ceyhan_user)
    _open_ticket(client, lng_user)

    listed = client.get("/api/tickets", headers=super_admin).json()
    assert {"PIBM", "LNG"} <= {t["site_code"] for t in listed}


# --- Mesajlaşma ------------------------------------------------------------

def test_messaging_round_trip(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    client.post(
        f"/api/tickets/{ticket['id']}/messages",
        headers=ceyhan_admin,
        json={"body": "Hangi beden gerekiyor?"},
    )
    detail = client.post(
        f"/api/tickets/{ticket['id']}/messages",
        headers=ceyhan_user,
        json={"body": "42-44 beden."},
    ).json()

    bodies = [m["body"] for m in detail["messages"]]
    assert "Hangi beden gerekiyor?" in bodies
    assert "42-44 beden." in bodies


def test_admin_reply_starts_response_clock(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)
    assert ticket["first_response_at"] is None
    assert ticket["response_hours"] is None

    detail = client.post(
        f"/api/tickets/{ticket['id']}/messages",
        headers=ceyhan_admin,
        json={"body": "İlgileniyoruz."},
    ).json()

    assert detail["first_response_at"] is not None
    assert detail["response_hours"] is not None


def test_internal_notes_are_hidden_from_users(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    client.post(
        f"/api/tickets/{ticket['id']}/messages",
        headers=ceyhan_admin,
        json={"body": "Ambar sayımı şüpheli, kontrol et.", "is_internal": True},
    )

    admin_view = client.get(f"/api/tickets/{ticket['id']}", headers=ceyhan_admin).json()
    user_view = client.get(f"/api/tickets/{ticket['id']}", headers=ceyhan_user).json()

    assert any(m["is_internal"] for m in admin_view["messages"])
    assert all(not m["is_internal"] for m in user_view["messages"])


def test_internal_note_does_not_start_response_clock(api, ceyhan_user, ceyhan_admin):
    """İç not kullanıcıya görünmez, dolayısıyla bir yanıt sayılmaz."""
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    detail = client.post(
        f"/api/tickets/{ticket['id']}/messages",
        headers=ceyhan_admin,
        json={"body": "Kendime not", "is_internal": True},
    ).json()

    assert detail["first_response_at"] is None


def test_user_cannot_write_internal_note(api, ceyhan_user):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    response = client.post(
        f"/api/tickets/{ticket['id']}/messages",
        headers=ceyhan_user,
        json={"body": "gizli", "is_internal": True},
    )
    assert response.status_code == 403


# --- Yanıt yolu 1: sipariş üret --------------------------------------------

def test_admin_resolves_by_creating_order(api, ceyhan_user, ceyhan_admin, super_admin):
    client, factory = api
    catalog_id = _catalog_id(client, super_admin, "Baret")
    ticket = _open_ticket(
        client, ceyhan_user, catalog_id=catalog_id, item_description=None,
        quantity_requested=40,
    )

    detail = client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "ORDERED"},
    ).json()

    assert detail["status"] == "ORDERED"
    assert detail["order_id"] is not None

    with factory() as session:
        order = session.get(Order, detail["order_id"])
        assert order.quantity == 40
        assert order.site_id == ticket["site_id"]
        assert order.catalog_id == catalog_id
        assert "talebinden oluşturuldu" in order.note

    # Karar, talebin akışına sistem mesajı olarak düşmeli.
    assert any(m["is_system"] for m in detail["messages"])


def test_order_quantity_can_be_overridden(api, ceyhan_user, ceyhan_admin, super_admin):
    client, factory = api
    catalog_id = _catalog_id(client, super_admin, "Baret")
    ticket = _open_ticket(
        client, ceyhan_user, catalog_id=catalog_id, item_description=None,
        quantity_requested=40,
    )

    detail = client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "ORDERED", "order_quantity": 25},
    ).json()

    with factory() as session:
        assert session.get(Order, detail["order_id"]).quantity == 25


def test_ordering_requires_catalog_link(api, ceyhan_user, ceyhan_admin):
    """Serbest metinle açılmış talepten doğrudan sipariş üretilemez."""
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)  # yalnızca item_description var

    response = client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "ORDERED"},
    )
    assert response.status_code == 422
    assert "katalog" in response.json()["detail"].lower()


def test_ticket_order_appears_on_kanban(api, ceyhan_user, ceyhan_admin, super_admin):
    """Sahadan gelen talep ile otomatik öneri aynı kuyrukta buluşmalı."""
    client, _ = api
    catalog_id = _catalog_id(client, super_admin, "Baret")
    ticket = _open_ticket(
        client, ceyhan_user, catalog_id=catalog_id, item_description=None
    )
    detail = client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "ORDERED"},
    ).json()

    board = client.get("/api/orders/board", headers=ceyhan_admin).json()
    ids = {o["id"] for column in board["columns"] for o in column["orders"]}
    assert detail["order_id"] in ids


# --- Yanıt yolu 2: gerekçeyle kapat ----------------------------------------

def test_admin_resolves_without_order(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    detail = client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={
            "to_status": "RESOLVED",
            "note": "Depoda 120 adet mevcut; ambar kaydı güncellendi.",
        },
    ).json()

    assert detail["status"] == "RESOLVED"
    assert detail["order_id"] is None
    assert "ambar kaydı" in detail["resolution_note"]


def test_resolution_without_note_is_rejected(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    response = client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "REJECTED"},
    )
    assert response.status_code == 409
    assert "açıklama" in response.json()["detail"]


def test_resolution_note_is_visible_to_user(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)
    client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "REJECTED", "note": "Bu kalem merkezden karşılanacak."},
    )

    user_view = client.get(f"/api/tickets/{ticket['id']}", headers=ceyhan_user).json()
    assert user_view["resolution_note"] == "Bu kalem merkezden karşılanacak."
    assert any("merkezden karşılanacak" in m["body"] for m in user_view["messages"])


# --- Yetki ve durum kuralları ----------------------------------------------

def test_site_admin_cannot_resolve_another_sites_ticket(api, lng_user, ceyhan_admin):
    client, _ = api
    foreign = _open_ticket(client, lng_user)

    response = client.post(
        f"/api/tickets/{foreign['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "RESOLVED", "note": "olmaz"},
    )
    assert response.status_code == 403


def test_user_cannot_resolve_own_ticket(api, ceyhan_user):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    response = client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_user,
        json={"to_status": "RESOLVED", "note": "kendim hallettim"},
    )
    assert response.status_code == 403


def test_user_can_close_own_resolved_ticket(api, ceyhan_user, ceyhan_admin):
    """Kapanış onayının sahadan gelmesi, işin gerçekten bittiğini gösterir."""
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)
    client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "RESOLVED", "note": "Stok mevcut."},
    )

    detail = client.post(f"/api/tickets/{ticket['id']}/close", headers=ceyhan_user).json()
    assert detail["status"] == "CLOSED"


def test_open_ticket_cannot_be_closed_directly(api, ceyhan_user):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)

    response = client.post(f"/api/tickets/{ticket['id']}/close", headers=ceyhan_user)
    assert response.status_code == 409


def test_closed_ticket_rejects_new_messages(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    ticket = _open_ticket(client, ceyhan_user)
    client.post(
        f"/api/tickets/{ticket['id']}/resolve",
        headers=ceyhan_admin,
        json={"to_status": "RESOLVED", "note": "Tamam."},
    )
    client.post(f"/api/tickets/{ticket['id']}/close", headers=ceyhan_user)

    response = client.post(
        f"/api/tickets/{ticket['id']}/messages",
        headers=ceyhan_user,
        json={"body": "bir şey daha"},
    )
    assert response.status_code == 409


# --- Kuyruk sıralaması ve özet ---------------------------------------------

def test_queue_puts_unanswered_and_critical_first(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    _open_ticket(client, ceyhan_user, title="Düşük öncelikli", urgency="LOW")
    critical = _open_ticket(client, ceyhan_user, title="Kritik durum", urgency="CRITICAL")

    listed = client.get("/api/tickets", headers=ceyhan_admin).json()
    unanswered = [t for t in listed if t["first_response_at"] is None]

    assert unanswered[0]["id"] == critical["id"] or unanswered[0]["urgency"] == "CRITICAL"


def test_answered_tickets_sink_below_unanswered(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    answered = _open_ticket(client, ceyhan_user, title="Yanıtlanmış", urgency="CRITICAL")
    client.post(
        f"/api/tickets/{answered['id']}/messages",
        headers=ceyhan_admin,
        json={"body": "Bakıyoruz."},
    )
    _open_ticket(client, ceyhan_user, title="Yeni gelen", urgency="LOW")

    listed = client.get("/api/tickets", headers=ceyhan_admin).json()
    positions = {t["title"]: index for index, t in enumerate(listed)}

    # Kritik ama yanıtlanmış olan, yanıtlanmamış düşük öncelikliden SONRA gelmeli.
    assert positions["Yeni gelen"] < positions["Yanıtlanmış"]


def test_queue_summary_reports_health(api, ceyhan_user, ceyhan_admin):
    client, _ = api
    _open_ticket(client, ceyhan_user, urgency="CRITICAL")

    summary = client.get("/api/tickets/summary", headers=ceyhan_admin).json()
    assert summary["open_count"] >= 1
    assert summary["unanswered_count"] >= 1
    assert summary["critical_count"] >= 1
    assert summary["oldest_open_hours"] is not None


def test_seed_provides_demo_tickets(api, super_admin):
    """Yönetici kuyruğu boş açılmamalı."""
    client, _ = api
    listed = client.get("/api/tickets", headers=super_admin).json()
    assert len(listed) >= 5
    assert any(t["urgency"] == "CRITICAL" for t in listed)
    assert any(t["status"] == "RESOLVED" for t in listed)


def test_ticket_options_expose_turkish_labels(api, ceyhan_user):
    client, _ = api
    options = client.get("/api/tickets/meta/options", headers=ceyhan_user).json()

    types = {o["value"]: o["label"] for o in options["types"]}
    assert types["STOCK_SHORTAGE"] == "Stok azaldı"
    urgencies = {o["value"]: o["label"] for o in options["urgencies"]}
    assert "Kritik" in urgencies["CRITICAL"]
