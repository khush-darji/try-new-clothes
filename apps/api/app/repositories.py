"""Data access for the API. Every query is scoped to the acting user."""

import secrets
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import ColumnElement, any_, func, literal, or_, select, update
from sqlalchemy import delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app import models, signing
from app.db import tables as t
from app.services import body_shape


class NotFoundError(Exception):
    pass


def parse_ids(raw: list[str]) -> list[uuid.UUID]:
    try:
        return [uuid.UUID(r) for r in raw]
    except ValueError as e:
        raise NotFoundError("Unknown id") from e


# ---------- mapping ORM -> API models ----------

def garment_out(g: t.Garment) -> models.Garment:
    price = (
        models.Price(amount=float(g.price_amount), currency=g.price_currency)
        if g.price_amount is not None and g.price_currency
        else None
    )
    return models.Garment(
        id=str(g.id), category=cast(models.GarmentCategory, g.category), season=cast(models.GarmentSeason, g.season),
        title=g.title, imageUrl=signing.sign_url(g.image_url, g.user_id),
        originalImageUrl=signing.sign_url(g.original_image_url, g.user_id) if g.original_image_url else None,
        productUrl=g.product_url,
        brand=g.brand, price=price, colors=list(g.colors),
        favourite=g.favourite,
    )


def try_on_out(r: t.TryOnResult) -> models.TryOnResult:
    return models.TryOnResult(
        id=str(r.id), imageUrl=r.image_url, request=models.TryOnRequest(**r.request),
        identityScore=r.identity_score, createdAt=r.created_at.isoformat(),
    )


def _look_season(look: t.SavedLook) -> models.GarmentSeason:
    """Winter if it has winter pieces and no summer ones, and vice versa; otherwise all-season."""
    seasons = {g.garment.season for g in look.garments}
    if "winter" in seasons and "summer" not in seasons:
        return "winter"
    if "summer" in seasons and "winter" not in seasons:
        return "summer"
    return "all"


def _renders(look: t.SavedLook) -> list[t.TryOnResult]:
    return sorted((x.try_on for x in look.try_ons), key=lambda r: r.created_at, reverse=True)


def look_out(look: t.SavedLook) -> models.SavedLook:
    latest = look.exports[0] if look.exports else None
    renders = _renders(look)
    return models.SavedLook(
        occasion=cast(models.Occasion | None, look.occasion),
        favourite=look.favourite,
        note=look.note,
        season=_look_season(look),
        thumbnailUrl=renders[0].image_url if renders else None,
        id=str(look.id),
        name=look.name,
        garmentIds=[str(g.garment_id) for g in look.garments],
        tryOnResultIds=[str(r.try_on_result_id) for r in look.try_ons],
        suggestions=[models.SuggestionItem(**s) for s in look.suggestions],
        export=models.LookExport(glbUrl=latest.glb_url, usdzUrl=latest.usdz_url, status=cast(models.LookExportStatus, latest.status))
        if latest
        else None,
        createdAt=look.created_at.isoformat(),
    )


# ---------- uploads (TNC-15) ----------

async def add_upload(session: AsyncSession, user_id: uuid.UUID, content_type: str, data: bytes) -> t.Upload:
    row = t.Upload(user_id=user_id, content_type=content_type, data=data)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def add_render_image(session: AsyncSession, user_id: uuid.UUID, content_type: str, data: bytes) -> t.RenderImage:
    row = t.RenderImage(user_id=user_id, content_type=content_type, data=data)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def get_render_image_by_link(session: AsyncSession, render_id: str) -> t.RenderImage:
    """Served to whoever holds the unguessable link (<img> can't send tokens), like /photos."""
    try:
        key = uuid.UUID(render_id)
    except ValueError as e:
        raise NotFoundError from e
    row = await session.get(t.RenderImage, key)
    if row is None:
        raise NotFoundError
    return row


async def get_upload(session: AsyncSession, user_id: uuid.UUID, upload_id: str) -> t.Upload:
    try:
        key = uuid.UUID(upload_id)
    except ValueError as e:
        raise NotFoundError from e
    row = await session.scalar(select(t.Upload).where(t.Upload.id == key, t.Upload.user_id == user_id))
    if row is None:
        raise NotFoundError
    return row


async def get_upload_by_link(session: AsyncSession, upload_id: str) -> t.Upload:
    """Load an upload for the signed-URL endpoint; the caller must verify the signature (TNC-58)."""
    try:
        key = uuid.UUID(upload_id)
    except ValueError as e:
        raise NotFoundError from e
    row = await session.get(t.Upload, key)
    if row is None:
        raise NotFoundError
    return row


# ---------- my photos (TNC-12) ----------

def person_photo_out(row: t.PersonPhoto, image_url: str) -> models.PersonPhoto:
    return models.PersonPhoto(id=str(row.id), imageUrl=signing.sign_url(image_url, row.user_id), isDefault=row.is_default, createdAt=row.created_at.isoformat())


async def list_person_photos(session: AsyncSession, user_id: uuid.UUID) -> list[t.PersonPhoto]:
    q = select(t.PersonPhoto).where(t.PersonPhoto.user_id == user_id).order_by(t.PersonPhoto.created_at.desc(), t.PersonPhoto.id)
    return list((await session.scalars(q)).all())


async def add_person_photo(session: AsyncSession, user_id: uuid.UUID, content_type: str, data: bytes) -> t.PersonPhoto:
    has_default = await session.scalar(
        select(t.PersonPhoto.id).where(t.PersonPhoto.user_id == user_id, t.PersonPhoto.is_default).limit(1)
    )
    row = t.PersonPhoto(user_id=user_id, storage_key="db", content_type=content_type, data=data, is_default=has_default is None)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def get_person_photo(session: AsyncSession, user_id: uuid.UUID, photo_id: str) -> t.PersonPhoto:
    try:
        key = uuid.UUID(photo_id)
    except ValueError as e:
        raise NotFoundError from e
    row = await session.scalar(select(t.PersonPhoto).where(t.PersonPhoto.id == key, t.PersonPhoto.user_id == user_id))
    if row is None:
        raise NotFoundError
    return row


async def get_person_photo_by_link(session: AsyncSession, photo_id: str) -> t.PersonPhoto:
    """Load a photo for the signed-URL endpoint; the caller must verify the signature (TNC-58)."""
    try:
        key = uuid.UUID(photo_id)
    except ValueError as e:
        raise NotFoundError from e
    row = await session.get(t.PersonPhoto, key)
    if row is None:
        raise NotFoundError
    return row


async def default_person_photo(session: AsyncSession, user_id: uuid.UUID) -> t.PersonPhoto | None:
    return await session.scalar(select(t.PersonPhoto).where(t.PersonPhoto.user_id == user_id, t.PersonPhoto.is_default))


async def set_default_person_photo(session: AsyncSession, user_id: uuid.UUID, photo_id: str) -> t.PersonPhoto:
    row = await get_person_photo(session, user_id, photo_id)
    if not row.is_default:
        await session.execute(
            update(t.PersonPhoto).where(t.PersonPhoto.user_id == user_id, t.PersonPhoto.is_default).values(is_default=False)
        )
        row.is_default = True
        await session.commit()
        await session.refresh(row)
    return row


async def delete_person_photo(session: AsyncSession, user_id: uuid.UUID, photo_id: str) -> None:
    """Deletes the stored bytes; try-on results keep no reference (FK is SET NULL). Promotes the newest
    remaining photo when the default is deleted."""
    row = await get_person_photo(session, user_id, photo_id)
    was_default = row.is_default
    await session.delete(row)
    await session.flush()
    if was_default:
        newest = await session.scalar(
            select(t.PersonPhoto).where(t.PersonPhoto.user_id == user_id).order_by(t.PersonPhoto.created_at.desc()).limit(1)
        )
        if newest is not None:
            newest.is_default = True
    await session.commit()


# ---------- garments ----------

async def add_garment(session: AsyncSession, user_id: uuid.UUID, g: models.Garment) -> t.Garment:
    row = t.Garment(
        user_id=user_id, category=g.category, season=g.season, title=g.title, image_url=signing.bare(g.imageUrl),
        original_image_url=signing.bare(g.originalImageUrl) if g.originalImageUrl else None, product_url=g.productUrl,
        brand=g.brand, colors=g.colors,
        price_amount=Decimal(str(g.price.amount)) if g.price else None,
        price_currency=g.price.currency.upper()[:3] if g.price else None,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def get_garments(session: AsyncSession, user_id: uuid.UUID, ids: list[str]) -> list[t.Garment]:
    """Return the user's garments in the requested order; raise if any id is unknown."""
    wanted = parse_ids(ids)
    rows = (
        await session.scalars(select(t.Garment).where(t.Garment.user_id == user_id, t.Garment.id.in_(wanted)))
    ).all()
    by_id = {r.id: r for r in rows}
    if len(by_id) != len(set(wanted)):
        raise NotFoundError("Unknown garment id(s)")
    return [by_id[i] for i in wanted]


# ---------- try-on ----------

async def add_try_on(
    session: AsyncSession, user_id: uuid.UUID, req: models.TryOnRequest, garments: list[t.Garment],
    image_url: str, identity_score: float,
) -> t.TryOnResult:
    photo_id: uuid.UUID | None = None
    try:  # personPhotoId becomes a real photo once uploads land (TNC-12)
        candidate = uuid.UUID(req.personPhotoId)
        owned = await session.scalar(
            select(t.PersonPhoto.id).where(t.PersonPhoto.id == candidate, t.PersonPhoto.user_id == user_id)
        )
        photo_id = owned
    except ValueError:
        pass
    row = t.TryOnResult(
        user_id=user_id, person_photo_id=photo_id, image_url=image_url, pose=req.pose, makeup=req.makeup,
        identity_score=identity_score, request=req.model_dump(),
        garments=[t.TryOnResultGarment(garment_id=g.id, position=i) for i, g in enumerate(garments)],
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


# ---------- saved looks ----------

async def list_looks(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    season: str | None = None,
    occasion: str | None = None,
    q: str | None = None,
    sort: str = "newest",
    favourite: bool | None = None,
) -> list[t.SavedLook]:
    stmt = select(t.SavedLook).where(t.SavedLook.user_id == user_id)
    newest = t.SavedLook.created_at.desc()
    if sort == "oldest":
        stmt = stmt.order_by(t.SavedLook.created_at.asc())
    elif sort == "name":  # case-insensitive A-Z, ties newest first
        stmt = stmt.order_by(func.lower(t.SavedLook.name), newest)
    else:
        stmt = stmt.order_by(newest)
    for term in (q or "").lower().split()[:5]:  # every word must match the name or the note (LIKE wildcards escaped)
        like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                func.lower(t.SavedLook.name).like(like, escape="\\"),
                func.lower(func.coalesce(t.SavedLook.note, "")).like(like, escape="\\"),
            )
        )
    if occasion:
        stmt = stmt.where(t.SavedLook.occasion == occasion)
    if favourite:
        stmt = stmt.where(t.SavedLook.favourite.is_(True))
    looks = list((await session.scalars(stmt)).all())
    if season and season != "all":  # summer/winter also include all-season looks
        looks = [lk for lk in looks if _look_season(lk) in (season, "all")]
    return looks


async def looks_summary(session: AsyncSession, user_id: uuid.UUID) -> models.LooksSummary:
    looks = list((await session.scalars(select(t.SavedLook).where(t.SavedLook.user_id == user_id))).all())
    by_season: dict[str, int] = {}
    for lk in looks:
        season = _look_season(lk)
        by_season[season] = by_season.get(season, 0) + 1
    by_occasion: dict[str, int] = {}
    for lk in looks:
        if lk.occasion:
            by_occasion[lk.occasion] = by_occasion.get(lk.occasion, 0) + 1
    return models.LooksSummary(
        total=len(looks),
        favourites=sum(1 for lk in looks if lk.favourite),
        bySeason=by_season,
        byOccasion=by_occasion,
    )


async def get_look(session: AsyncSession, user_id: uuid.UUID, look_id: str) -> t.SavedLook:
    (lid,) = parse_ids([look_id])
    look = await session.scalar(select(t.SavedLook).where(t.SavedLook.id == lid, t.SavedLook.user_id == user_id))
    if look is None:
        raise NotFoundError("Unknown look id")
    return look


def share_out(look: t.SavedLook) -> models.ShareState:
    tok = look.share_token
    return models.ShareState(enabled=bool(tok), token=tok, path=f"/s/{tok}" if tok else None)


async def set_share(session: AsyncSession, user_id: uuid.UUID, look_id: str, enabled: bool) -> t.SavedLook:
    """Create (keeping an existing) or revoke the public link. A revoked token never works again."""
    look = await get_look(session, user_id, look_id)
    if enabled and not look.share_token:
        look.share_token = secrets.token_urlsafe(24)
    elif not enabled:
        look.share_token = None
    await session.commit()
    return look


async def get_shared_look(session: AsyncSession, token: str) -> models.SharedLook:
    look = await session.scalar(select(t.SavedLook).where(t.SavedLook.share_token == token))
    if look is None or not token:
        raise NotFoundError("This link is not available")
    renders = _renders(look)
    return models.SharedLook(
        name=look.name,
        occasion=cast(models.Occasion | None, look.occasion),
        season=_look_season(look),
        imageUrl=renders[0].image_url if renders else None,
        items=[
            models.SharedItem(
                title=g.garment.title, category=g.garment.category, brand=g.garment.brand,  # type: ignore[arg-type]
                price=garment_out(g.garment).price, productUrl=g.garment.product_url,
            )
            for g in look.garments
        ],
    )


def look_detail_out(look: t.SavedLook) -> models.LookDetail:
    return models.LookDetail(
        look=look_out(look),
        garments=[garment_out(g.garment) for g in look.garments],
        tryOns=[try_on_out(r) for r in _renders(look)],
    )


async def update_look(session: AsyncSession, user_id: uuid.UUID, look_id: str, body: models.LookUpdate) -> t.SavedLook:
    look = await get_look(session, user_id, look_id)
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name"):
        look.name = changes["name"]
    if "occasion" in changes:
        look.occasion = changes["occasion"]
    if changes.get("note") is not None:
        look.note = changes["note"].strip() or None
    if changes.get("favourite") is not None:
        look.favourite = changes["favourite"]
    await session.commit()
    return await _reload_look(session, look.id)


async def delete_look(session: AsyncSession, user_id: uuid.UUID, look_id: str) -> None:
    """Delete the look, its exports, and its renders unless another look still uses them."""
    look = await get_look(session, user_id, look_id)
    render_ids = [x.try_on_result_id for x in look.try_ons]
    await session.delete(look)
    await session.flush()
    if render_ids:
        still_used = set(
            (await session.scalars(
                select(t.SavedLookTryOn.try_on_result_id).where(t.SavedLookTryOn.try_on_result_id.in_(render_ids))
            )).all()
        )
        orphaned = [r for r in render_ids if r not in still_used]
        if orphaned:
            await session.execute(
                sa_delete(t.TryOnResult).where(t.TryOnResult.id.in_(orphaned), t.TryOnResult.user_id == user_id)
            )
    await session.commit()


def export_out(e: t.LookExport) -> models.ExportVersion:
    """Export state without links; signed links are added by the router."""
    return models.ExportVersion(version=e.version, status=e.status, error=e.error)  # type: ignore[arg-type]


async def start_export(session: AsyncSession, user_id: uuid.UUID, look_id: str) -> t.LookExport:
    """Queue a new export version (pending) of one of my looks. Versions are never overwritten."""
    look = await get_look(session, user_id, look_id)
    await session.execute(select(t.SavedLook.id).where(t.SavedLook.id == look.id).with_for_update())
    top = await session.scalar(select(func.max(t.LookExport.version)).where(t.LookExport.saved_look_id == look.id))
    row = t.LookExport(saved_look_id=look.id, version=(top or 0) + 1, status="pending")
    session.add(row)
    await session.commit()
    return row


async def get_export(session: AsyncSession, user_id: uuid.UUID, look_id: str, version: int) -> t.LookExport:
    look = await get_look(session, user_id, look_id)
    row = await session.scalar(
        select(t.LookExport).where(t.LookExport.saved_look_id == look.id, t.LookExport.version == version)
    )
    if row is None:
        raise NotFoundError("Export not found")
    return row


async def finish_export(
    session: AsyncSession, export_id: uuid.UUID, glb: bytes | None, usdz: bytes | None, error: str | None
) -> None:
    row = await session.get(t.LookExport, export_id)
    if row is None:  # the look was deleted while the job ran
        return
    row.glb_data, row.usdz_data, row.error = glb, usdz, error
    row.status = "ready" if error is None else "failed"
    await session.commit()


async def attach_render(session: AsyncSession, look: t.SavedLook, render: t.TryOnResult) -> t.SavedLook:
    session.add(t.SavedLookTryOn(saved_look_id=look.id, try_on_result_id=render.id))
    await session.commit()
    return await _reload_look(session, look.id)


async def _reload_look(session: AsyncSession, look_id: uuid.UUID) -> t.SavedLook:
    session.expire_all()
    return (await session.scalars(select(t.SavedLook).where(t.SavedLook.id == look_id))).one()


async def add_look(session: AsyncSession, user_id: uuid.UUID, body: models.SavedLookIn) -> t.SavedLook:
    garments = await get_garments(session, user_id, body.garmentIds)
    try_on_ids = parse_ids(body.tryOnResultIds)
    if try_on_ids:
        found = set(
            (
                await session.scalars(
                    select(t.TryOnResult.id).where(
                        t.TryOnResult.user_id == user_id, t.TryOnResult.id.in_(try_on_ids)
                    )
                )
            ).all()
        )
        if found != set(try_on_ids):
            raise NotFoundError("Unknown try-on result id(s)")

    look = t.SavedLook(
        user_id=user_id,
        name=body.name,
        occasion=body.occasion,
        suggestions=[s.model_dump() for s in body.suggestions],
        garments=[t.SavedLookGarment(garment_id=g.id, position=i) for i, g in enumerate(garments)],
        try_ons=[t.SavedLookTryOn(try_on_result_id=i) for i in dict.fromkeys(try_on_ids)],
    )
    if body.export:
        look.exports = [
            t.LookExport(version=1, status=body.export.status, glb_url=body.export.glbUrl,
                         usdz_url=body.export.usdzUrl)
        ]
    session.add(look)
    await session.commit()
    return await _reload_look(session, look.id)


async def duplicate_look(session: AsyncSession, user_id: uuid.UUID, look_id: str) -> t.SavedLook:
    """TNC-74: copy a look (garments, renders, occasion, suggestions). Not shared, no exports."""
    src = await get_look(session, user_id, look_id)
    suffix = " (copy)"
    copy = t.SavedLook(
        user_id=user_id,
        name=src.name[: 200 - len(suffix)] + suffix,
        occasion=src.occasion,
        note=src.note,
        suggestions=list(src.suggestions),
        garments=[t.SavedLookGarment(garment_id=g.garment_id, position=g.position) for g in src.garments],
        try_ons=[t.SavedLookTryOn(try_on_result_id=r.try_on_result_id) for r in src.try_ons],
    )
    session.add(copy)
    await session.commit()
    return await _reload_look(session, copy.id)


# ---------- body profile ----------

def _num(v: Decimal | None) -> float | None:
    return float(v) if v is not None else None


def _measurements(row: t.BodyProfile | None) -> dict[str, float | None]:
    if row is None:
        return {"chestCm": None, "waistCm": None, "hipCm": None}
    return {"chestCm": _num(row.chest_cm), "waistCm": _num(row.waist_cm), "hipCm": _num(row.hip_cm)}


async def current_shape_key(session: AsyncSession, user_id: uuid.UUID, row: t.BodyProfile | None) -> str:
    photo = await default_person_photo(session, user_id)
    return body_shape.fit_key(str(photo.id) if photo else None, _num(row.height_cm) if row else None, _measurements(row))


async def body_profile_for(session: AsyncSession, user_id: uuid.UUID) -> models.BodyProfile:
    row = await get_body_profile(session, user_id)
    return body_profile_out(row, await current_shape_key(session, user_id, row) if row and row.shape_betas else None)


async def fit_body_shape(
    session: AsyncSession, user_id: uuid.UUID, fitter: body_shape.ShapeFitter
) -> t.BodyProfile:
    """Fit (or reuse the cached fit of) the user's body shape. Raises NothingToFit / FitterUnavailable."""
    row = await get_body_profile(session, user_id)
    key = await current_shape_key(session, user_id, row)
    if row is not None and row.shape_betas and row.shape_fit_key == key and row.shape_method == fitter.method:
        return row  # unchanged photo and measurements: keep the cached fit
    photo = await default_person_photo(session, user_id)
    height = _num(row.height_cm) if row else None
    meas = _measurements(row)
    if photo is None and height is None and not any(meas.values()):
        raise body_shape.NothingToFit
    betas = await run_in_threadpool(fitter.fit, photo.data if photo else None, height, meas)
    row = row or t.BodyProfile(user_id=user_id)
    row.shape_betas = betas
    row.shape_fit_key = key
    row.shape_method = fitter.method
    row.shape_fitted_at = datetime.now(UTC)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


def body_profile_out(row: t.BodyProfile | None, current_key: str | None = None) -> models.BodyProfile:
    if row is None:
        return models.BodyProfile()
    shape = None
    if row.shape_betas and row.shape_fitted_at:
        shape = models.BodyShape(
            betas=list(row.shape_betas),
            method=row.shape_method or "basic",
            fittedAt=row.shape_fitted_at.isoformat(),
            stale=current_key is not None and current_key != row.shape_fit_key,
        )
    return models.BodyProfile(
        heightCm=_num(row.height_cm),
        measurements=models.BodyMeasurements(
            chestCm=_num(row.chest_cm), waistCm=_num(row.waist_cm), hipCm=_num(row.hip_cm)
        ),
        shapeModelUrl=row.shape_model_url,
        shape=shape,
        updatedAt=row.updated_at.isoformat(),
    )


async def get_body_profile(session: AsyncSession, user_id: uuid.UUID) -> t.BodyProfile | None:
    return await session.get(t.BodyProfile, user_id)


async def save_body_profile(
    session: AsyncSession, user_id: uuid.UUID, body: models.BodyProfileIn
) -> t.BodyProfile:
    """Replace the user's editable measurements. shape_model_url is system-owned and kept as is."""
    row = await session.get(t.BodyProfile, user_id) or t.BodyProfile(user_id=user_id)
    def dec(v: float | None) -> Decimal | None:
        return Decimal(str(round(v, 1))) if v is not None else None

    row.height_cm = dec(body.heightCm)
    row.chest_cm = dec(body.measurements.chestCm)
    row.waist_cm = dec(body.measurements.waistCm)
    row.hip_cm = dec(body.measurements.hipCm)
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


# ---------- wardrobe (TNC-18) ----------

async def list_garments(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    category: str | None,
    season: str | None,
    color: str | None,
    q: str | None = None,
    favourite: bool | None = None,
    sort: str = "newest",
) -> list[t.Garment]:
    stmt = select(t.Garment).where(t.Garment.user_id == user_id)
    if favourite:
        stmt = stmt.where(t.Garment.favourite.is_(True))
    terms = (q or "").lower().split()[:5]
    for term in terms:
        # Every word must match the title, brand, category or a colour (LIKE wildcards escaped).
        like = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(
            or_(
                func.lower(func.coalesce(t.Garment.title, "")).like(like, escape="\\"),
                func.lower(func.coalesce(t.Garment.brand, "")).like(like, escape="\\"),
                t.Garment.category.like(like, escape="\\"),
                func.lower(func.array_to_string(t.Garment.colors, " ")).like(like, escape="\\"),
            )
        )
    if category:
        stmt = stmt.where(t.Garment.category == category)
    if season:
        # "all"-season garments suit every season.
        stmt = stmt.where(t.Garment.season.in_([season, "all"]) if season != "all" else t.Garment.season == "all")
    if color:
        stmt = stmt.where(literal(color) == any_(t.Garment.colors))
    newest = t.Garment.created_at.desc()
    order: list[ColumnElement[Any]]
    if sort == "oldest":
        order = [t.Garment.created_at.asc()]
    elif sort in ("name", "brand"):
        col = t.Garment.title if sort == "name" else t.Garment.brand
        # Case-insensitive A-Z; garments without a value go last, ties newest first.
        order = [col.is_(None), func.lower(col), newest]
    else:
        order = [newest]
    return list((await session.scalars(stmt.order_by(*order))).all())


async def wardrobe_summary(session: AsyncSession, user_id: uuid.UUID) -> models.WardrobeSummary:
    rows = (
        await session.execute(
            select(t.Garment.category, func.count(), func.count().filter(t.Garment.favourite.is_(True)))
            .where(t.Garment.user_id == user_id)
            .group_by(t.Garment.category)
        )
    ).all()
    return models.WardrobeSummary(
        total=sum(n for _, n, _ in rows),
        favourites=sum(f for _, _, f in rows),
        byCategory={c: n for c, n, _ in rows},
    )


async def delete_garment(session: AsyncSession, user_id: uuid.UUID, garment_id: str) -> None:
    """Remove a garment and its stored image files. Saved looks and try-on results keep working: the
    join rows cascade away (FK), the looks themselves stay."""
    (row,) = await get_garments(session, user_id, [garment_id])
    links = {u for u in (row.image_url, row.original_image_url) if u}
    await session.delete(row)
    await session.flush()
    for link in links:
        marker_at = link.rfind("/uploads/")
        if marker_at < 0:
            continue
        try:
            key = uuid.UUID(link[marker_at + len("/uploads/") :])
        except ValueError:
            continue
        still_used = await session.scalar(
            select(t.Garment.id)
            .where(t.Garment.user_id == user_id, (t.Garment.image_url == link) | (t.Garment.original_image_url == link))
            .limit(1)
        )
        if still_used is None:
            upload = await session.scalar(select(t.Upload).where(t.Upload.id == key, t.Upload.user_id == user_id))
            if upload is not None:
                await session.delete(upload)
    await session.commit()


async def update_garment(
    session: AsyncSession, user_id: uuid.UUID, garment_id: str, body: models.GarmentUpdate
) -> t.Garment:
    (row,) = await get_garments(session, user_id, [garment_id])
    changes = body.model_dump(exclude_unset=True)
    for field, column in (("title", "title"), ("category", "category"), ("season", "season")):
        if changes.get(field) is not None:
            setattr(row, column, changes[field])
    if changes.get("brand") is not None:
        row.brand = changes["brand"]
    if changes.get("favourite") is not None:
        row.favourite = changes["favourite"]
    if "colors" in changes and changes["colors"] is not None:
        row.colors = [c.strip().lower() for c in changes["colors"] if c.strip()][:3]
    await session.commit()
    await session.refresh(row)
    return row
