"""
Bildirim Sayaçları
====================

Navigasyondaki rozetleri besleyen tek uç nokta.

**Neden tek uç nokta?** Rozetler üç ayrı alandan (talep, sipariş, kullanıcı
kaydı) besleniyor. Arayüz bunları üç ayrı istekle çekseydi her sayfa
geçişinde ve her yoklamada üç gidiş-dönüş olurdu. Burada üçü de birer
COUNT sorgusu; tek istekte dönmeleri hem ucuz hem tutarlı (aynı anın
görüntüsü).

**Neden yalnızca "eylem bekleyen" işler sayılıyor?** Rozet, kullanıcıya
"burada senden bir şey bekleniyor" der. Tedarikçide bekleyen bir sipariş
ya da yanıtlanmış ama henüz kapanmamış bir talep bu tanıma girmez;
sayılsalardı rozet sürekli yanar ve kullanıcı onu görmezden gelmeye
başlardı — bildirimin işe yaramaz hale gelmesinin en yaygın yolu budur.

**Kapsam, YETKİ kapsamıdır — arayüzdeki yerleşke filtresi DEĞİL.** Yerleşke
yöneticisi zaten yalnızca kendi birimini sayar. Sistem yöneticisi ise
arayüzde tek bir yerleşkeye filtre uygulamış olsa bile rozet tüm birimleri
sayar: rozet "seni bekleyen iş" demektir ve bir görünüm filtresi yüzünden
bekleyen işin gizlenmesi, sistemin sessizce iş kaybetmesi anlamına gelirdi.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..core.enums import UserRole
from ..repositories import orders as orders_repo
from ..repositories import tickets as tickets_repo
from ..repositories import users as users_repo
from ..schemas import NotificationCounts
from .deps import CurrentUser, DbSession, resolve_site_scope

router = APIRouter(prefix="/api", tags=["bildirimler"])

#: Rozet gösterilen sayfaların hepsi yönetici sayfası. Saha kullanıcısı ve
#: görüntüleyici için sayaçlar sıfır döner — onlara ait bir eylem kuyruğu yok.
_ADMIN_ROLES = {UserRole.SUPER_ADMIN.value, UserRole.SITE_ADMIN.value}


@router.get("/notifications", response_model=NotificationCounts)
async def notification_counts(
    session: DbSession, user: CurrentUser
) -> NotificationCounts:
    """Oturumdaki kullanıcıyı bekleyen iş sayıları."""
    if user.role not in _ADMIN_ROLES:
        # Sıfırlarla dönüyoruz, 403 değil: arayüz bu uç noktayı her oturum
        # için çağırıyor ve rolü ayrıca denetlemek zorunda kalmamalı.
        return NotificationCounts(
            unanswered_tickets=0,
            orders_awaiting_action=0,
            pending_users=0,
            total=0,
        )

    site_id = resolve_site_scope(user, None)

    unanswered = tickets_repo.count_unanswered(session, site_id=site_id)
    awaiting_orders = orders_repo.count_awaiting_action(session, site_id=site_id)
    pending = users_repo.count_pending(session, user)

    return NotificationCounts(
        unanswered_tickets=unanswered,
        orders_awaiting_action=awaiting_orders,
        pending_users=pending,
        total=unanswered + awaiting_orders + pending,
    )
