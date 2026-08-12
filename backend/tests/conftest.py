"""
Ortak test altyapısı
======================

Veritabanı testleri, dosya sistemine dokunmamak için bellek içi bir SQLite
üzerinde çalışır. Her test kendi boş şemasıyla başlar; testler arası sızıntı
olmaz.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base


@pytest.fixture()
def db_engine() -> Iterator[Engine]:
    """Bellek içi SQLite motoru.

    StaticPool + tek bağlantı: ":memory:" veritabanı bağlantı kapanınca yok
    olduğundan, aynı bağlantının tüm oturumlarca paylaşılması gerekir.
    """
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _record):  # pragma: no cover - basit pragma
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    import app.db.models  # noqa: F401  (tabloları metadata'ya kaydeder)

    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Iterator[Session]:
    factory = sessionmaker(bind=db_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def seeded_session(db_session: Session) -> Session:
    """Sentetik veriyle doldurulmuş oturum."""
    from app.db.seed import seed_database

    seed_database(db_session, force=True)
    return db_session
