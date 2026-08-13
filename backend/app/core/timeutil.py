"""
Zaman Damgası Yardımcısı
==========================

Tek bir kural: **sistemdeki tüm zaman damgaları UTC'dir ve saat dilimi
bilgisi TAŞIMAZ (naive)**.

Neden? Şemadaki sütunlar `DateTime` (timezone=False) türünde. Saat dilimi
bilgisi taşıyan bir değer yazıldığında SQLite bunu düşürür; okunduğunda
naive döner. Kod bazı yerlerde aware, bazı yerlerde naive değerlerle
çalışırsa şu hata çıkar:

    TypeError: can't subtract offset-naive and offset-aware datetimes

Üstelik bu hata sinsi: yeni oluşturulmuş bir nesne bellekte hâlâ aware
değeri tuttuğundan aynı istek içinde sorun çıkmaz, ancak nesne
veritabanından yeniden okununca patlar.

Bu yüzden yazma tarafında saat dilimi bilgisi bilinçli olarak düşürülür;
"UTC" anlamı korunur, temsil biçimi sütunla uyumlu kalır. Sunum katmanı
(arayüz) değerleri kullanıcının yerel saatine çevirir.

Kurumsal dağıtımda PostgreSQL'e geçilirse `DateTime(timezone=True)` ve
aware değerler tercih edilmelidir; o zaman bu modül tek noktadan
değiştirilir.
"""

from __future__ import annotations

from datetime import datetime, timezone


def utcnow() -> datetime:
    """Şu anki UTC zamanı, saat dilimi bilgisi olmadan."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def as_naive_utc(value: datetime | None) -> datetime | None:
    """Dışarıdan gelen (aware olabilecek) bir değeri naive UTC'ye çevirir.

    API'den ISO 8601 biçiminde saat dilimli bir tarih gelebilir; kalıcılığa
    yazmadan önce normalleştirilmelidir.
    """
    if value is None:
        return None
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)
