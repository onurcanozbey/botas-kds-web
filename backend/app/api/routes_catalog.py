"""
Katalog, Kategori ve Parametre Uç Noktaları
=============================================

Okuma herkese (giriş yapmış), yazma yalnızca Yöneticiye açıktır. Yetki
denetimi rota gövdesinde değil, bağımlılık enjeksiyonuyla yapılır.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError

from ..core.enums import (
    CATEGORY_LABELS,
    INVENTORY_POLICY_LABELS,
    REVIEW_POLICY_LABELS,
    Category,
    label_for,
)
from ..core.policy_router import default_demand_model, resolve_policy
from ..db.models import CategoryParameter, Site
from ..repositories import audit, catalog as catalog_repo, inventory as inventory_repo
from ..schemas import (
    CatalogItemCreate,
    CatalogItemOut,
    CatalogItemUpdate,
    CategoryCreate,
    CategoryInfo,
    CategoryParameterOut,
    CategoryParameterUpdate,
    SiteCreate,
    SiteOut,
    SiteUpdate,
)
from .deps import CurrentUser, DbSession, SuperAdminUser
from .site_view import build_site_list

router = APIRouter(prefix="/api", tags=["katalog"])


def _to_item_out(item) -> CatalogItemOut:
    return CatalogItemOut(
        id=item.id,
        code=item.code,
        display_name=item.display_name,
        category=item.category,
        subcategory=item.subcategory,
        item=item.item,
        unit_cost_try=item.unit_cost_try,
        holding_cost_rate=item.holding_cost_rate,
        order_cost_try=item.order_cost_try,
        lead_time_days=item.lead_time_days,
        lead_time_std_days=item.lead_time_std_days,
        demand_model_type=item.demand_model_type,
        shelf_life_days=item.shelf_life_days,
        criticality_class=item.criticality_class,
        weibull_shape_k=item.weibull_shape_k,
        weibull_scale_lambda=item.weibull_scale_lambda,
        abc_class=item.abc_class,
        is_active=item.is_active,
    )


def _to_parameter_out(parameters) -> CategoryParameterOut:
    return CategoryParameterOut(
        category=parameters.category,
        label=catalog_repo.category_label(parameters.category),
        service_level=parameters.service_level,
        review_policy=parameters.review_policy,
        review_period_days=parameters.review_period_days,
        default_order_cost_try=parameters.default_order_cost_try,
        default_holding_cost_rate=parameters.default_holding_cost_rate,
        default_lead_time_days=parameters.default_lead_time_days,
        default_lead_time_std_days=parameters.default_lead_time_std_days,
        underage_cost_try=parameters.underage_cost_try,
        overage_cost_try=parameters.overage_cost_try,
        annual_horizon_months=parameters.annual_horizon_months,
    )


# ---------------------------------------------------------------------------
# Yerleşkeler ve kategoriler
# ---------------------------------------------------------------------------

@router.get("/sites", response_model=list[SiteOut])
async def list_sites(session: DbSession, _user: CurrentUser) -> list[SiteOut]:
    """Etkin yerleşkeler. Arayüzdeki yerleşke seçici bunu kullanır."""
    return build_site_list(session)


#: Kodda tanımlı kategoriler. Bunlar silinemez/pasifleştirilemez: hesaplama
#: motorlarının yerleşik eşlemesi ve sentetik veri üreteci onlara dayanır.
BUILTIN_CATEGORIES = frozenset(c.value for c in Category)


def _to_category_info(
    category: str,
    params: CategoryParameter | None,
    item_count: int,
) -> CategoryInfo:
    decision = resolve_policy(
        category,
        review_policy_override=params.review_policy if params else None,
        policy_override=params.policy if params else None,
    )
    return CategoryInfo(
        category=category,
        label=catalog_repo.category_label(category, params),
        policy=decision.policy.value,
        policy_label=INVENTORY_POLICY_LABELS[decision.policy],
        policy_rationale=decision.rationale,
        review_policy=decision.review_policy.value,
        review_policy_label=REVIEW_POLICY_LABELS[decision.review_policy],
        default_demand_model=(
            (params.default_demand_model if params else None)
            or default_demand_model(category)
        ),
        item_count=item_count,
        is_active=params.is_active if params else True,
        is_builtin=category in BUILTIN_CATEGORIES,
    )


@router.get("/categories", response_model=list[CategoryInfo])
async def list_categories(
    session: DbSession,
    _user: CurrentUser,
    include_inactive: bool = Query(False, description="Pasif kategorileri de getir"),
) -> list[CategoryInfo]:
    """Kategoriler ve her birine atanmış politika profili.

    Arayüz, "bu kalem neden farklı hesaplanıyor?" sorusunu yanıtlamak için
    politika gerekçesini buradan alır.
    """
    counts = catalog_repo.count_by_category(session)
    parameters = {p.category: p for p in catalog_repo.list_parameters(session)}

    # Yerleşik kategoriler, henüz parametre satırı açılmamış olsa bile
    # listelenir; aksi halde boş bir veritabanında kategori seçici bomboş
    # açılırdı.
    codes = sorted(set(parameters) | BUILTIN_CATEGORIES)

    output: list[CategoryInfo] = []
    for category in codes:
        params = parameters.get(category)
        if not include_inactive and params is not None and not params.is_active:
            continue
        output.append(_to_category_info(category, params, counts.get(category, 0)))
    return output


@router.post(
    "/categories", response_model=CategoryInfo, status_code=status.HTTP_201_CREATED
)
async def create_category(
    payload: CategoryCreate, session: DbSession, admin: SuperAdminUser
) -> CategoryInfo:
    """Yeni kategori tanımlar ve hesaplama motorunu seçer.

    Motor seçimi zorunlu: kategori, sistemde yalnızca bir etiket değil, bir
    matematik tercihidir. Seçim yapılmadan eklenen bir kategori sessizce
    Weibull+EOQ'ya düşer ve kullanıcı bunu fark etmezdi.
    """
    if catalog_repo.get_parameters(session, payload.category) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{payload.category}' kodlu kategori zaten var.",
        )

    created = catalog_repo.create_category(session, payload.model_dump())

    audit.record(
        session,
        username=admin.username,
        action="category.create",
        entity_type="category",
        entity_id=created.id,
        detail={"kategori": payload.category, "politika": payload.policy},
    )
    session.commit()
    session.refresh(created)
    return _to_category_info(payload.category, created, 0)


# ---------------------------------------------------------------------------
# Katalog CRUD
# ---------------------------------------------------------------------------

@router.get("/catalog", response_model=list[CatalogItemOut])
async def list_catalog(
    session: DbSession,
    _user: CurrentUser,
    category: str | None = Query(None, description="Kategoriye göre filtrele"),
    include_inactive: bool = Query(False, description="Pasif kalemleri de getir"),
) -> list[CatalogItemOut]:
    items = catalog_repo.list_items(
        session, category=category, include_inactive=include_inactive
    )
    return [_to_item_out(item) for item in items]


@router.post("/catalog", response_model=CatalogItemOut, status_code=status.HTTP_201_CREATED)
async def create_catalog_item(
    payload: CatalogItemCreate, session: DbSession, admin: SuperAdminUser
) -> CatalogItemOut:
    """Yeni envanter kalemi (ürün) ekler (yalnızca Sistem Yöneticisi)."""
    if catalog_repo.get_item_by_code(session, payload.code):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{payload.code}' kodlu bir kalem zaten var.",
        )

    # Kategori artık serbest metin değil, seçilebilir bir kayıt. Doğrulamadan
    # geçmeyen bir kategori kodu, hiçbir politikaya bağlı olmayan ve arayüzde
    # ham kod olarak görünen sahipsiz bir kalem üretirdi.
    if payload.category not in catalog_repo.supported_category_values(session):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"'{payload.category}' geçerli bir kategori değil. Önce "
                "kategori tanımlayın."
            ),
        )

    data = payload.model_dump()
    params = catalog_repo.get_parameters(session, payload.category)
    # Talep modeli belirtilmemişse kategorinin varsayılanı kullanılır.
    data["demand_model_type"] = (
        data.get("demand_model_type")
        or (params.default_demand_model if params else None)
        or default_demand_model(payload.category)
    )

    try:
        item = catalog_repo.create_item(session, data)
        # Kategori parametresi yoksa oluştur ki hesap sonradan çökmesin.
        catalog_repo.get_or_create_parameters(session, payload.category)
        audit.record(
            session,
            username=admin.username,
            action="catalog.create",
            entity_type="catalog",
            entity_id=item.id,
            detail={"kod": item.code, "kategori": item.category},
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Kalem eklenemedi; kod benzersiz olmalıdır.",
        ) from exc

    return _to_item_out(item)


@router.patch("/catalog/{catalog_id}", response_model=CatalogItemOut)
async def update_catalog_item(
    catalog_id: int, payload: CatalogItemUpdate, session: DbSession, admin: SuperAdminUser
) -> CatalogItemOut:
    item = catalog_repo.get_item(session, catalog_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Kalem bulunamadı.")

    changes = payload.model_dump(exclude_unset=True)
    diff = catalog_repo.update_item(session, item, changes)

    if diff:
        audit.record(
            session,
            username=admin.username,
            action="catalog.update",
            entity_type="catalog",
            entity_id=item.id,
            detail=diff,
        )
    session.commit()
    return _to_item_out(item)


@router.delete(
    "/catalog/{catalog_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    # 204 gövdesiz olmak zorunda. `from __future__ import annotations`
    # yüzünden dönüş türü metin olarak geldiğinden FastAPI onu bir yanıt
    # modeli sanıyor; ikisini de açıkça belirtip bunu engelliyoruz.
    response_model=None,
    response_class=Response,
)
async def deactivate_catalog_item(
    catalog_id: int, session: DbSession, admin: SuperAdminUser
) -> None:
    """Kalemi pasifleştirir.

    Fiziksel silme YAPILMAZ: geçmiş siparişler ve stok hareketleri bu
    kaleme referans verir, silmek denetim izini kırardı.
    """
    item = catalog_repo.get_item(session, catalog_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Kalem bulunamadı.")

    catalog_repo.deactivate_item(session, item)
    audit.record(
        session,
        username=admin.username,
        action="catalog.deactivate",
        entity_type="catalog",
        entity_id=item.id,
        detail={"kod": item.code},
    )
    session.commit()


# ---------------------------------------------------------------------------
# Kategori parametreleri
# ---------------------------------------------------------------------------

@router.get("/parameters", response_model=list[CategoryParameterOut])
async def list_parameters(session: DbSession, _user: CurrentUser) -> list[CategoryParameterOut]:
    return [_to_parameter_out(p) for p in catalog_repo.list_parameters(session)]


@router.put("/parameters/{category}", response_model=CategoryParameterOut)
async def update_parameters(
    category: str, payload: CategoryParameterUpdate, session: DbSession, admin: SuperAdminUser
) -> CategoryParameterOut:
    """Kategori politikasını günceller (yalnızca Yönetici)."""
    parameters = catalog_repo.get_parameters(session, category)
    if parameters is None:
        raise HTTPException(
            status_code=404, detail=f"'{category}' kategorisi için parametre bulunamadı."
        )

    changes = payload.model_dump(exclude_unset=True)

    # Periyodik rejim seçildiyse gözden geçirme aralığı zorunludur; aksi
    # halde hesap sessizce varsayılana düşer ve kullanıcı fark etmez.
    target_policy = changes.get("review_policy", parameters.review_policy)
    target_period = changes.get("review_period_days", parameters.review_period_days)
    if target_policy == "PERIODIC" and not target_period:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Periyodik gözden geçirme seçildiğinde 'review_period_days' "
                "belirtilmelidir (örn. 30 gün)."
            ),
        )

    # Yerleşik kategoriler pasifleştirilemez: sentetik veri üreteci ve
    # yerleşik politika eşlemesi onlara dayanıyor, kapatılmaları sistemin
    # kendi verisini tutarsız hale getirirdi.
    if changes.get("is_active") is False:
        if category in BUILTIN_CATEGORIES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Yerleşik kategoriler pasifleştirilemez.",
            )
        in_use = catalog_repo.category_in_use(session, category)
        if in_use:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Bu kategoriye bağlı {in_use} etkin kalem var. Önce "
                    "kalemleri başka bir kategoriye taşıyın veya pasifleştirin."
                ),
            )

    diff = catalog_repo.update_parameters(session, parameters, changes)
    if diff:
        audit.record(
            session,
            username=admin.username,
            action="parameters.update",
            entity_type="category_parameters",
            entity_id=category,
            detail=diff,
        )
    session.commit()
    return _to_parameter_out(parameters)


# ---------------------------------------------------------------------------
# Bölge (yerleşke) yönetimi
# ---------------------------------------------------------------------------

def _assert_no_parent_cycle(session, site_id: int, parent_id: int | None) -> None:
    """Üst birim zincirinin kendine dönmediğini doğrular.

    Döngü oluşursa hiyerarşi derinliği hesabı ve arayüzdeki ağaç sonsuz
    döngüye girer. Kayıt yazılmadan ÖNCE denetlenir.
    """
    seen = {site_id}
    current = parent_id
    while current is not None:
        if current in seen:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Birim kendi alt biriminin altına bağlanamaz.",
            )
        seen.add(current)
        parent = session.get(Site, current)
        if parent is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Seçilen üst birim bulunamadı.",
            )
        current = parent.parent_id


@router.post("/sites", response_model=SiteOut, status_code=status.HTTP_201_CREATED)
async def create_site(
    payload: SiteCreate, session: DbSession, admin: SuperAdminUser
) -> SiteOut:
    """Yeni bölge/yerleşke tanımlar."""
    if inventory_repo.get_site_by_code(session, payload.code) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{payload.code}' kodlu birim zaten var.",
        )

    if payload.parent_id is not None and session.get(Site, payload.parent_id) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Seçilen üst birim bulunamadı.",
        )

    site = Site(**payload.model_dump())
    session.add(site)
    session.flush()

    audit.record(
        session,
        username=admin.username,
        action="site.create",
        entity_type="site",
        entity_id=site.id,
        detail={"kod": site.code, "ad": site.name, "tip": site.site_type},
    )
    session.commit()

    # `include_inactive`: pasifleştirme de bu uç noktadan yapılıyor;
    # yalnızca etkinlere bakan bir liste kendi yanıtını bulamazdı.
    return next(
        s for s in build_site_list(session, include_inactive=True) if s.id == site.id
    )


@router.patch("/sites/{site_id}", response_model=SiteOut)
async def update_site(
    site_id: int, payload: SiteUpdate, session: DbSession, admin: SuperAdminUser
) -> SiteOut:
    """Birim bilgilerini günceller.

    Pasifleştirme burada yapılır (`is_active=false`); fiziksel silme yoktur.
    Stok, sipariş, talep ve olay kayıtları birime referans verdiği için
    silme bu geçmişi sahipsiz bırakırdı.
    """
    site = session.get(Site, site_id)
    if site is None:
        raise HTTPException(status_code=404, detail="Birim bulunamadı.")

    changes = payload.model_dump(exclude_unset=True)

    if "parent_id" in changes:
        # 0, "üst birimi kaldır" anlamına gelir; şemada ge=0 ile buna izin
        # verildi çünkü None "alanı gönderme" ile karışırdı.
        parent_id = changes["parent_id"] or None
        if parent_id is not None:
            _assert_no_parent_cycle(session, site_id, parent_id)
        changes["parent_id"] = parent_id

    if changes.get("is_active") is False:
        active_users = inventory_repo.count_active_users(session, site_id)
        if active_users:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Bu birime bağlı {active_users} etkin kullanıcı var. "
                    "Önce kullanıcıları başka bir birime taşıyın."
                ),
            )

    diff: dict[str, dict] = {}
    for field, value in changes.items():
        old = getattr(site, field)
        if old != value:
            diff[field] = {"onceki": old, "yeni": value}
            setattr(site, field, value)

    if diff:
        audit.record(
            session,
            username=admin.username,
            action="site.update",
            entity_type="site",
            entity_id=site.id,
            detail=diff,
        )
    session.commit()

    # `include_inactive`: pasifleştirme de bu uç noktadan yapılıyor;
    # yalnızca etkinlere bakan bir liste kendi yanıtını bulamazdı.
    return next(
        s for s in build_site_list(session, include_inactive=True) if s.id == site.id
    )
