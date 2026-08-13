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
    SITE_TYPE_LABELS,
    INVENTORY_POLICY_LABELS,
    REVIEW_POLICY_LABELS,
    label_for,
)
from ..core.policy_router import default_demand_model, resolve_policy
from ..repositories import audit, catalog as catalog_repo, inventory as inventory_repo
from ..schemas import (
    CatalogItemCreate,
    CatalogItemOut,
    CatalogItemUpdate,
    CategoryInfo,
    CategoryParameterOut,
    CategoryParameterUpdate,
    SiteOut,
)
from .deps import CurrentUser, DbSession, SuperAdminUser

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
    sites = inventory_repo.list_sites(session)
    by_id = {s.id: s for s in sites}

    def depth_of(site) -> int:
        """Hiyerarşideki derinlik. Döngüye karşı üst sınır uygulanır —
        bozuk bir parent zinciri arayüzü sonsuz döngüye sokmamalı."""
        depth, current, guard = 0, site, 0
        while current.parent_id and guard < 10:
            current = by_id.get(current.parent_id)
            if current is None:
                break
            depth += 1
            guard += 1
        return depth

    return [
        SiteOut(
            id=site.id,
            code=site.code,
            name=site.name,
            site_type=site.site_type,
            site_type_label=label_for(site.site_type, SITE_TYPE_LABELS),
            parent_id=site.parent_id,
            parent_name=by_id[site.parent_id].name if site.parent_id in by_id else None,
            city=site.city,
            district=site.district,
            location=site.display_location,
            description=site.description,
            is_active=site.is_active,
            depth=depth_of(site),
        )
        for site in sites
    ]


@router.get("/categories", response_model=list[CategoryInfo])
async def list_categories(session: DbSession, _user: CurrentUser) -> list[CategoryInfo]:
    """Kategoriler ve her birine atanmış politika profili.

    Arayüz, "bu kalem neden farklı hesaplanıyor?" sorusunu yanıtlamak için
    politika gerekçesini buradan alır.
    """
    counts = catalog_repo.count_by_category(session)
    parameters = {p.category: p for p in catalog_repo.list_parameters(session)}

    output: list[CategoryInfo] = []
    for category in catalog_repo.supported_category_values():
        params = parameters.get(category)
        decision = resolve_policy(
            category,
            review_policy_override=params.review_policy if params else None,
        )
        output.append(
            CategoryInfo(
                category=category,
                label=label_for(category, CATEGORY_LABELS),
                policy=decision.policy.value,
                policy_label=INVENTORY_POLICY_LABELS[decision.policy],
                policy_rationale=decision.rationale,
                review_policy=decision.review_policy.value,
                review_policy_label=REVIEW_POLICY_LABELS[decision.review_policy],
                default_demand_model=default_demand_model(category),
                item_count=counts.get(category, 0),
            )
        )
    return output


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
    """Yeni envanter kalemi ekler (yalnızca Yönetici)."""
    if catalog_repo.get_item_by_code(session, payload.code):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{payload.code}' kodlu bir kalem zaten var.",
        )

    data = payload.model_dump()
    # Talep modeli belirtilmemişse kategorinin varsayılanı kullanılır.
    data["demand_model_type"] = data.get("demand_model_type") or default_demand_model(
        payload.category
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
