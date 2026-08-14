"""
Bildirim Sayaçları
====================

Navigasyondaki rozetleri besleyen tek uç nokta.

**Neden tek uç nokta?** Rozetler iki ayrı alandan (talep, sipariş)
besleniyor. Arayüz bunları iki ayrı istekle çekseydi her sayfa geçişinde
ve her yoklamada iki gidiş-dönüş olurdu. Burada ikisi de birer COUNT
sorgusu; tek istekte dönmeleri hem ucuz hem tutarlı (aynı anın görüntüsü).

**Neden yalnızca "eylem bekleyen" işler sayılıyor?** Rozet, kullanıcıya
"burada senden bir şey bekleniyor" der. Tedarikçide bekleyen bir sipariş
ya da yanıtlanmış ama henüz kapanmamış bir talep bu tanıma girmez;
sayılsalardı rozet sürekli yanar ve kullanıcı onu görmezden gelmeye
başlardı — bildirimin işe yaramaz hale gelmesinin en yaygın yolu budur.

**İki ayrı daraltma var ve ikisi de uygulanıyor:**

1. **Yetki kapsamı** — yerleşke yöneticisi yalnızca kendi birimini sayar.
   Bu zorunlu; `resolve_site_scope` sunucu tarafında dayatıyor.
2. **Arayüzdeki yerleşke seçicisi** — `site_id` sorgu parametresi.

İkincisi bir süre bilinçli olarak uygulanmıyordu ("görünüm filtresi bekleyen
işi gizlemesin" gerekçesiyle). Sonuç, aynı ekranda açık bir çelişkiydi:
kullanıcı bir yerleşke seçtiğinde liste boşalıyor, sayfadaki "Yanıtlanmamış"
kartı 0 yazıyor, ama kenar çubuğundaki rozet 3 demeye devam ediyordu — rozet
bozuk sanılıyordu. Rozet artık listeyle aynı kümeyi sayıyor; filtre dışında
kalan iş ise `outside_scope` ile bildiriliyor, arayüz onu ayrıca gösteriyor.
Böylece hem tutarlılık hem de "hiçbir iş sessizce kaybolmasın" korunuyor.
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from ..core.enums import UserRole
from ..repositories import orders as orders_repo
from ..repositories import tickets as tickets_repo
from ..schemas import NotificationCounts
from .deps import CurrentUser, DbSession, resolve_site_scope

router = APIRouter(prefix="/api", tags=["bildirimler"])

#: Rozet gösterilen sayfaların hepsi yönetici sayfası. Saha kullanıcısı ve
#: görüntüleyici için sayaçlar sıfır döner — onlara ait bir eylem kuyruğu yok.
_ADMIN_ROLES = {UserRole.SUPER_ADMIN.value, UserRole.SITE_ADMIN.value}


def _pending(session, *, site_id: int | None) -> tuple[int, int]:
    """Verilen kapsamdaki (yanıtsız talep, karar bekleyen sipariş) çifti."""
    return (
        tickets_repo.count_unanswered(session, site_id=site_id),
        orders_repo.count_awaiting_action(session, site_id=site_id),
    )


@router.get("/notifications", response_model=NotificationCounts)
async def notification_counts(
    session: DbSession,
    user: CurrentUser,
    site_id: int | None = Query(
        None, description="Arayüzdeki yerleşke filtresi. Boşsa yetki kapsamının tamamı."
    ),
) -> NotificationCounts:
    """Oturumdaki kullanıcıyı bekleyen iş sayıları."""
    if user.role not in _ADMIN_ROLES:
        # Sıfırlarla dönüyoruz, 403 değil: arayüz bu uç noktayı her oturum
        # için çağırıyor ve rolü ayrıca denetlemek zorunda kalmamalı.
        return NotificationCounts(
            unanswered_tickets=0, orders_awaiting_action=0, total=0, outside_scope=0
        )

    # Yetki kapsamı her hâlükârda dayatılır: yerleşke yöneticisi başka bir
    # birimin kimliğini geçirse bile `resolve_site_scope` kendi birimine
    # sabitler.
    yetki_kapsami = resolve_site_scope(user, None)
    secili = resolve_site_scope(user, site_id)

    unanswered, awaiting = _pending(session, site_id=secili)
    total = unanswered + awaiting

    # Filtre gerçekten daraltıyorsa dışarıda kalanı da hesapla. Daraltmıyorsa
    # ikinci sorgu çifti hiç çalışmıyor — yaygın durum bu.
    outside = 0
    if secili != yetki_kapsami:
        kapsam_unanswered, kapsam_awaiting = _pending(session, site_id=yetki_kapsami)
        outside = max(0, (kapsam_unanswered + kapsam_awaiting) - total)

    return NotificationCounts(
        unanswered_tickets=unanswered,
        orders_awaiting_action=awaiting,
        total=total,
        outside_scope=outside,
    )
