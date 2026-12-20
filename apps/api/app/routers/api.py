import secrets
import time
import uuid
from typing import Literal

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import account, signing, usage
from app import repositories as repo
from app.config import Settings, get_settings
from app.db import tables as t
from app.db.session import get_session, get_sessionmaker
from app.deps import current_user_id, get_user
from app.models import (
    BodyProfile,
    BodyProfileIn,
    ExportVersion,
    Garment,
    GarmentSource,
    GarmentSourceUpload,
    GarmentUpdate,
    HairstylePreview,
    HairstylePreviewRequest,
    LookDetail,
    LooksSummary,
    LookUpdate,
    Me,
    OutfitSuggestions,
    PersonPhoto,
    RenderRequest,
    SavedLook,
    SavedLookIn,
    SharedLook,
    ShareState,
    SuggestionTryOnRequest,
    SuggestionTryOnResult,
    SuggestRequest,
    TryOnRequest,
    TryOnResult,
    UploadResult,
    Usage,
    UsageReport,
    WardrobeSummary,
)
from app.services import (
    avatar,
    body_shape,
    face_identity,
    garment_mesh,
    hairstyle,
    ingest,
    look_export,
    normalize,
    repose,
    stylist,
    tryon,
)
from app.services.uploads import MAX_UPLOAD_BYTES, PERSON_MIN_SIDE, UploadError, validate_image

router = APIRouter()


@router.get("/me", response_model=Me)
async def me(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Me:
    return _me(await get_user(session, user_id), settings)


def _me(user, settings: Settings) -> Me:  # type: ignore[no-untyped-def]
    consent = user.photo_consent_at.isoformat() if user.photo_consent_at else None
    return Me(id=str(user.id), email=user.email, authMode=settings.auth_mode, photoConsentAt=consent)


@router.get("/me/usage", response_model=Usage)
async def my_usage(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Usage:
    data = await usage.summary(session, user_id, settings)
    return Usage.model_validate({"tryOn": data["try_on"], "suggestions": data["suggestions"]})


@router.get("/admin/usage", response_model=UsageReport)
async def admin_usage(
    days: int = Query(14, ge=1, le=90),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> UsageReport:
    """Calls, failure rate, latency and cost per day across users. Only for ADMIN_USER_IDS."""
    if str(user_id) not in settings.admin_user_ids:
        raise HTTPException(403, "Not allowed")
    return UsageReport.model_validate({"days": await usage.daily_report(session, days)})


@router.post("/me/photo-consent", response_model=Me)
async def give_photo_consent(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Me:
    """The user agrees that their photos are processed by our AI providers (see /privacy)."""
    return _me(await account.set_photo_consent(session, user_id, True), settings)


@router.delete("/me/photo-consent", response_model=Me)
async def withdraw_photo_consent(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Me:
    return _me(await account.set_photo_consent(session, user_id, False), settings)


@router.delete("/me", status_code=204)
async def delete_me(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> None:
    """Delete my account and all my data (photos, body profile, garments, try-ons, looks, exports)."""
    await account.delete_account(session, user_id, settings)


@router.get("/me/body-profile", response_model=BodyProfile)
async def get_body_profile(
    session: AsyncSession = Depends(get_session), user_id: uuid.UUID = Depends(current_user_id)
) -> BodyProfile:
    return await repo.body_profile_for(session, user_id)


@router.put("/me/body-profile", response_model=BodyProfile)
async def put_body_profile(
    body: BodyProfileIn,
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> BodyProfile:
    """Only the signed-in user can change their own measurements (scoped by current_user_id)."""
    await repo.save_body_profile(session, user_id, body)
    return await repo.body_profile_for(session, user_id)


@router.get("/me/avatar.glb", response_class=Response)
async def get_avatar(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Response:
    """My rigged A-pose avatar (GLB): body from my locked shape, head textured with my own photo.

    Built on demand and never stored. Needs photo consent and a fitted (or fittable) body shape.
    """
    if (await get_user(session, user_id)).photo_consent_at is None:
        raise HTTPException(403, "Please review and accept how your photos are processed before building your avatar.")
    try:
        row = await repo.fit_body_shape(session, user_id, body_shape.get_fitter(settings.body_fitter))
    except body_shape.NothingToFit as e:
        raise HTTPException(422, "Add a photo or your height and measurements first.") from e
    except body_shape.FitterUnavailable as e:
        raise HTTPException(503, "Body shape fitting is not available right now.") from e
    photo = await repo.default_person_photo(session, user_id)
    try:
        glb = await run_in_threadpool(
            avatar.make_avatar, settings.avatar_backend, list(row.shape_betas or []), photo.data if photo else None
        )
    except avatar.AvatarUnavailable as e:
        raise HTTPException(503, "Your avatar is not available right now.") from e
    return Response(glb, media_type="model/gltf-binary", headers={"Cache-Control": "private, no-store"})


@router.post("/me/body-profile/fit", response_model=BodyProfile)
async def fit_body_shape(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> BodyProfile:
    """Estimate my body shape (SMPL-X betas) from my default photo and measurements.

    Reuses the stored fit unless the default photo or measurements changed. Needs photo consent.
    """
    if (await get_user(session, user_id)).photo_consent_at is None:
        raise HTTPException(403, "Please review and accept how your photos are processed before fitting your body shape.")
    try:
        await repo.fit_body_shape(session, user_id, body_shape.get_fitter(settings.body_fitter))
    except body_shape.NothingToFit as e:
        raise HTTPException(422, "Add a photo of yourself or your measurements first.") from e
    except body_shape.FitterUnavailable as e:
        raise HTTPException(503, "Body shape fitting is not available right now.") from e
    return await repo.body_profile_for(session, user_id)


async def read_limited_body(request: Request) -> bytes:
    """Read the request body, aborting with 413 once it passes MAX_UPLOAD_BYTES.

    Streams the body so a chunked request (no Content-Length) can't buffer more than the limit.
    """
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "That photo is too large (max 8 MB).")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "That photo is too large (max 8 MB).")
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/uploads", response_model=UploadResult, status_code=201)
async def upload_image(
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> UploadResult:
    """Upload a garment photo as the raw request body (Content-Type image/jpeg|png|webp, up to 8 MB).

    Pass the returned `id` to `POST /garments {kind: "upload", uploadId}`.
    """
    body = await read_limited_body(request)
    try:
        content_type = validate_image(body, request.headers.get("content-type", ""))
    except UploadError as e:
        raise HTTPException(e.status, str(e)) from e
    row = await repo.add_upload(session, user_id, content_type, body)
    return UploadResult(id=str(row.id), imageUrl=signing.sign_url(_upload_url(settings, str(row.id)), user_id, settings))


def _image_response(content_type: str, data: bytes) -> Response:
    return Response(
        data,
        media_type=content_type,
        headers={
            "Cache-Control": f"private, max-age={signing.TTL_SECONDS}",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/uploads/{upload_id}", include_in_schema=False)
async def get_upload_image(
    upload_id: str,
    exp: str | None = None,
    sig: str | None = None,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Served only with a valid, unexpired signature (TNC-58); <img> tags can't send tokens."""
    try:
        row = await repo.get_upload_by_link(session, upload_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown upload") from e
    if not signing.verify("uploads", upload_id, row.user_id, exp, sig, settings):
        raise HTTPException(403, "This link has expired. Reload to get a fresh one.")
    return _image_response(row.content_type, row.data)


def _upload_url(settings: Settings, upload_id: str) -> str:
    return f"{settings.public_api_url.rstrip('/')}/uploads/{upload_id}"


@router.get("/photos", response_model=list[PersonPhoto])
async def list_photos(
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> list[PersonPhoto]:
    rows = await repo.list_person_photos(session, user_id)
    return [repo.person_photo_out(r, _photo_url(settings, str(r.id))) for r in rows]


@router.post("/photos", response_model=PersonPhoto, status_code=201)
async def upload_photo(
    request: Request,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> PersonPhoto:
    """Upload a photo of yourself as the raw body (jpeg/png/webp, up to 8 MB). The first one becomes the default."""
    body = await read_limited_body(request)
    try:
        content_type = validate_image(body, request.headers.get("content-type", ""), PERSON_MIN_SIDE)
    except UploadError as e:
        raise HTTPException(e.status, str(e)) from e
    row = await repo.add_person_photo(session, user_id, content_type, body)
    return repo.person_photo_out(row, _photo_url(settings, str(row.id)))


@router.post("/photos/{photo_id}/default", response_model=PersonPhoto)
async def make_default_photo(
    photo_id: str,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> PersonPhoto:
    try:
        row = await repo.set_default_person_photo(session, user_id, photo_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown photo") from e
    return repo.person_photo_out(row, _photo_url(settings, str(row.id)))


@router.delete("/photos/{photo_id}", status_code=204)
async def delete_photo(
    photo_id: str,
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Response:
    try:
        await repo.delete_person_photo(session, user_id, photo_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown photo") from e
    return Response(status_code=204)


@router.get("/renders/{render_id}/image", include_in_schema=False)
async def get_render_image(render_id: str, session: AsyncSession = Depends(get_session)) -> Response:
    try:
        row = await repo.get_render_image_by_link(session, render_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown render") from e
    return Response(row.data, media_type=row.content_type, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/photos/{photo_id}/image", include_in_schema=False)
async def get_photo_image(
    photo_id: str,
    exp: str | None = None,
    sig: str | None = None,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> Response:
    try:
        row = await repo.get_person_photo_by_link(session, photo_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown photo") from e
    if not signing.verify("photos", photo_id, row.user_id, exp, sig, settings):
        raise HTTPException(403, "This link has expired. Reload to get a fresh one.")
    return _image_response(row.content_type, row.data)


def _photo_url(settings: Settings, photo_id: str) -> str:
    return f"{settings.public_api_url.rstrip('/')}/photos/{photo_id}/image"


@router.post("/garments", response_model=Garment)
async def create_garment(
    source: GarmentSource,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Garment:
    uploaded: tuple[str, bytes] | None = None
    if isinstance(source, GarmentSourceUpload) and source.uploadId is not None:
        try:
            row = await repo.get_upload(session, user_id, source.uploadId)
        except repo.NotFoundError as e:
            raise HTTPException(404, "Unknown upload id") from e
        uploaded = (_upload_url(settings, str(row.id)), row.data)
    try:
        garment = await ingest.ingest(source, settings, upload=uploaded)
    except ingest.IngestError as e:  # user-facing message, e.g. "upload a photo instead"
        raise HTTPException(422, str(e)) from e
    if uploaded is not None:  # keep the original, show a transparent cut-out on a standard canvas (TNC-17)
        cut = await run_in_threadpool(normalize.normalise, uploaded[1], settings.garment_segmenter)
        if cut is not None:
            cut_row = await repo.add_upload(session, user_id, "image/png", cut)
            garment = garment.model_copy(
                update={"imageUrl": _upload_url(settings, str(cut_row.id)), "originalImageUrl": uploaded[0]}
            )
    return repo.garment_out(await repo.add_garment(session, user_id, garment))


@router.get("/garments", response_model=list[Garment])
async def list_garments(
    category: Literal["top", "bottom", "dress", "outerwear", "shoes", "accessory"] | None = None,
    season: Literal["summer", "winter", "all"] | None = None,
    color: str | None = Query(default=None, max_length=30),
    q: str | None = Query(default=None, max_length=60),
    favourite: bool | None = None,
    sort: Literal["newest", "oldest", "name", "brand"] = "newest",
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> list[Garment]:
    """My wardrobe, newest first by default (`sort`: newest, oldest, name or brand A-Z, blanks last). `season=summer` also includes all-season garments.

    `q` is a case-insensitive search: every word must match the title, brand, category or a colour.
    """
    rows = await repo.list_garments(session, user_id, category=category, season=season, color=color, q=q, favourite=favourite, sort=sort)
    return [repo.garment_out(r) for r in rows]


@router.get("/garments/summary", response_model=WardrobeSummary)
async def wardrobe_summary(
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> WardrobeSummary:
    """TNC-71: total pieces, favourites and a count per category (only categories I own)."""
    return WardrobeSummary(**await repo.wardrobe_summary(session, user_id))


@router.patch("/garments/{garment_id}", response_model=Garment)
async def update_garment(
    garment_id: str,
    body: GarmentUpdate,
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Garment:
    """Correct detected category, season, colours or title."""
    try:
        return repo.garment_out(await repo.update_garment(session, user_id, garment_id, body))
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown garment id") from e


@router.delete("/garments/{garment_id}", status_code=204)
async def delete_garment(
    garment_id: str,
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Response:
    """Remove a garment and its stored images; saved looks that used it keep existing."""
    try:
        await repo.delete_garment(session, user_id, garment_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown garment id") from e
    return Response(status_code=204)


@router.post("/try-on", response_model=TryOnResult)
async def try_on(
    req: TryOnRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> TryOnResult:
    return repo.try_on_out(await _perform_try_on(session, user_id, settings, req))


@router.post("/hairstyle-preview", response_model=HairstylePreview)
async def hairstyle_preview(
    req: HairstylePreviewRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> HairstylePreview:
    """Preview a hairstyle on my photo: hair region only, then the real face is restored and re-checked."""
    if (await get_user(session, user_id)).photo_consent_at is None:
        raise HTTPException(403, "Please review and accept how your photos are processed before trying on.")
    person_url = await _person_url(session, user_id, settings, req.personPhotoId)  # chosen photo, else my default
    if person_url is None:
        raise HTTPException(404, "Add a photo of yourself first.")
    await usage.check_limit(session, user_id, "try_on", settings)
    async with usage.track(session, user_id, "try_on", settings):
        try:
            image_url = await hairstyle.preview(hairstyle.get_editor(settings.hair_backend), person_url, req.hairstyle)
        except hairstyle.HairstyleUnavailable as e:
            raise HTTPException(503, "Hairstyle preview is not available right now.") from e
        except Exception as e:
            raise HTTPException(422, "We couldn't read that photo. Try another one.") from e
        score = await tryon.identity_score(person_url, image_url)
        if score < settings.identity_threshold:
            raise HTTPException(
                409,
                "We couldn't keep your face unchanged in this preview, so it was discarded. "
                "Try again, or use a clearer, front-facing photo.",
            )
    return HairstylePreview(hairstyle=req.hairstyle, imageUrl=image_url, originalImageUrl=person_url, identityScore=score)


async def _person_url(session: AsyncSession, user_id: uuid.UUID, settings: Settings, photo_id: str) -> str | None:
    """The user's chosen photo, else their default one, else None (a garment photo stands in until they add one)."""
    row: t.PersonPhoto | None
    try:
        row = await repo.get_person_photo(session, user_id, photo_id)
    except repo.NotFoundError:
        row = await repo.default_person_photo(session, user_id)
    return signing.sign_url(_photo_url(settings, str(row.id)), user_id, settings) if row else None


async def _repose(session: AsyncSession, user_id: uuid.UUID, settings: Settings, image_url: str, pose: str) -> str:
    try:
        row = await repo.fit_body_shape(session, user_id, body_shape.get_fitter(settings.body_fitter))
        betas = list(row.shape_betas or [])
    except body_shape.NothingToFit:
        betas = [0.0] * body_shape.N_BETAS  # no photo or measurements yet: neutral shape, size is still checked later
    except body_shape.FitterUnavailable as e:
        raise HTTPException(503, "Body shape fitting is not available right now.") from e
    try:
        return await repose.repose(repose.get_reposer(settings.repose_backend), image_url, pose, betas)
    except repose.ReposeUnavailable as e:
        raise HTTPException(503, "Changing pose is not available right now. Try again with your own pose.") from e
    except repose.ShapeLockViolation as e:
        raise HTTPException(409, "This render changed your body shape, so it was discarded. Try again.") from e


async def _perform_try_on(session: AsyncSession, user_id: uuid.UUID, settings: Settings, req: TryOnRequest):  # type: ignore[no-untyped-def]
    """Shared by POST /try-on and look re-renders: consent, provider render, identity check, persist."""
    try:
        rows = await repo.get_garments(session, user_id, req.garmentIds)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    if (await get_user(session, user_id)).photo_consent_at is None:
        raise HTTPException(403, "Please review and accept how your photos are processed before trying on.")
    try:
        rows = tryon.layer_order(rows)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    req = req.model_copy(update={"garmentIds": [str(r.id) for r in rows]})
    garments = [repo.garment_out(r) for r in rows]
    person_url = await _person_url(session, user_id, settings, req.personPhotoId) or garments[0].imageUrl
    await usage.check_limit(session, user_id, "try_on", settings)
    async with usage.track(session, user_id, "try_on", settings):
        started = time.perf_counter()
        try:
            image_url = await tryon.get_provider(settings).render(person_url, garments, req)
            tryon.latency.record(time.perf_counter() - started)
            if repose.pose_params(req.pose) is not None:  # TNC-25: pose changes, the stored body shape never does
                image_url = await _repose(session, user_id, settings, image_url, req.pose)
            composited = False
            if settings.effective_face_composite:  # TNC-21: the real face goes back onto every render
                fixed = await tryon.face_composite(person_url, image_url)
                if fixed is not None:
                    image_url, composited = fixed, True
            score = await tryon.identity_score(person_url, image_url)
            if score < settings.identity_threshold and not composited:  # one retry: composite the real face back
                fixed = await tryon.face_composite(person_url, image_url)
                if fixed is not None:
                    score = await tryon.identity_score(person_url, fixed)
                    image_url = fixed
            if score < settings.identity_threshold:
                raise HTTPException(
                    409,
                    "We couldn't keep your face unchanged in this render, so it was discarded. "
                    "Try again, or use a clearer, front-facing photo.",
                )
            dev = await tryon.body_deviation(person_url, image_url)  # TNC-26: pose may change, size may not
            if dev is not None and dev > settings.body_tolerance:
                raise HTTPException(
                    409,
                    "This render changed your body proportions, so it was discarded. "
                    "Try again, or use a full-length, front-facing photo.",
                )
            if req.makeup == "light":  # after compositing and the identity check; colour changes only
                image_url = await tryon.light_makeup(image_url) or image_url
            image_url = await tryon.store_render(session, user_id, settings, image_url)
        except tryon.TryOnProviderError as e:
            raise HTTPException(e.status, str(e)) from e
    return await repo.add_try_on(session, user_id, req, rows, image_url, score)


@router.post("/suggestions", response_model=OutfitSuggestions)
async def suggestions(
    req: SuggestRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> OutfitSuggestions:
    try:
        (row,) = await repo.get_garments(session, user_id, [req.garmentId])
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown garment id") from e
    wardrobe: list[Garment] = []
    if req.mode != "shop":
        rows = await repo.list_garments(session, user_id, category=None, season=None, color=None)
        wardrobe = [repo.garment_out(r) for r in rows]
    await usage.check_limit(session, user_id, "suggestions", settings)
    async with usage.track(session, user_id, "suggestions", settings):
        result = await stylist.suggest(repo.garment_out(row), settings, wardrobe, req.mode)
        return await stylist.attach_products(result, settings, req)


# Suggestion kinds that can be rendered by the try-on provider (accessories follow later).
_TRYABLE_KINDS: dict[str, str] = {"top": "top", "bottom": "bottom", "outerwear": "outerwear", "shoes": "shoes"}


@router.post("/suggestions/try-on", response_model=SuggestionTryOnResult)
async def try_suggestion(
    req: SuggestionTryOnRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> SuggestionTryOnResult:
    """One tap: turn a suggestion into a garment and render it together with the current outfit."""
    await usage.check_limit(session, user_id, "try_on", settings)  # before a swatch garment is stored
    category = _TRYABLE_KINDS.get(req.suggestion.kind)
    if category is None:
        raise HTTPException(422, "Only clothes and shoes can be tried on from a suggestion for now.")
    try:
        base = await repo.get_garments(session, user_id, req.garmentIds)
    except repo.NotFoundError as e:
        raise HTTPException(404, "Unknown garment id") from e
    if (await get_user(session, user_id)).photo_consent_at is None:
        raise HTTPException(403, "Please review and accept how your photos are processed before trying on.")
    try:  # fail before storing anything when the new piece competes for a layer
        tryon.layer_order([*base, type("Piece", (), {"category": category})()])
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if req.suggestion.ownedGarmentId:  # TNC-33: an owned piece is used as is, nothing new is stored
        if req.suggestion.ownedGarmentId in req.garmentIds:
            raise HTTPException(422, "That piece is already in your outfit.")
        try:
            (owned,) = await repo.get_garments(session, user_id, [req.suggestion.ownedGarmentId])
        except repo.NotFoundError as e:
            raise HTTPException(404, "Unknown garment id") from e
        if owned.category != category:
            raise HTTPException(422, "Suggestion does not match the owned garment.")
        treq = TryOnRequest(personPhotoId="default", garmentIds=[*req.garmentIds, str(owned.id)], pose=req.pose, makeup=req.makeup)
        result = await _perform_try_on(session, user_id, settings, treq)
        return SuggestionTryOnResult(garment=repo.garment_out(owned), result=repo.try_on_out(result))
    link = req.suggestion.links[0].url if req.suggestion.links else None
    piece = Garment(
        category=category,  # type: ignore[arg-type]
        season=req.suggestion.season if req.suggestion.season in ("summer", "winter") else "all",
        title=req.suggestion.title,
        imageUrl=stylist.suggestion_swatch(req.suggestion.title, req.suggestion.colors),
        productUrl=link,
        colors=req.suggestion.colors,
    )
    row = await repo.add_garment(session, user_id, piece)
    treq = TryOnRequest(personPhotoId="default", garmentIds=[*req.garmentIds, str(row.id)], pose=req.pose, makeup=req.makeup)
    result = await _perform_try_on(session, user_id, settings, treq)
    return SuggestionTryOnResult(garment=repo.garment_out(row), result=repo.try_on_out(result))


@router.get("/looks", response_model=list[SavedLook])
async def list_looks(
    season: Literal["summer", "winter", "all"] | None = None,
    occasion: Literal["casual", "work", "party", "sport", "formal", "travel"] | None = None,
    q: str | None = Query(default=None, max_length=60),
    sort: Literal["newest", "oldest", "name"] = "newest",
    favourite: bool | None = None,
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> list[SavedLook]:
    """`q` is a case-insensitive search: every word must match the look name or private note. `sort`: newest (default), oldest or name A-Z."""
    looks = await repo.list_looks(session, user_id, season=season, occasion=occasion, q=q, sort=sort, favourite=favourite)
    return [repo.look_out(look) for look in looks]


@router.get("/looks/summary", response_model=LooksSummary)
async def looks_summary(
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> LooksSummary:
    """TNC-78: total saved looks, favourites and a count per season (only seasons I have looks for)."""
    return LooksSummary(**await repo.looks_summary(session, user_id))


@router.get("/looks/{look_id}/avatar.glb", response_class=Response)
async def get_look_avatar(
    look_id: str,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> Response:
    """My avatar wearing this look (GLB): garment templates draped in layer order on my locked body shape.

    Built on demand and never stored. Accessories have no 3D template yet and are left out.
    """
    try:
        look = await repo.get_look(session, user_id, look_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    glb = await _look_glb(session, user_id, settings, look)
    return Response(glb, media_type="model/gltf-binary", headers={"Cache-Control": "private, no-store"})


async def _look_glb(session: AsyncSession, user_id: uuid.UUID, settings: Settings, look: "t.SavedLook") -> bytes:
    """GLB of the user's avatar wearing the look; raises HTTPException with a user-facing reason."""
    if (await get_user(session, user_id)).photo_consent_at is None:
        raise HTTPException(403, "Please review and accept how your photos are processed before building your avatar.")
    try:
        row = await repo.fit_body_shape(session, user_id, body_shape.get_fitter(settings.body_fitter))
    except body_shape.NothingToFit as e:
        raise HTTPException(422, "Add a photo or your height and measurements first.") from e
    except body_shape.FitterUnavailable as e:
        raise HTTPException(503, "Body shape fitting is not available right now.") from e
    try:
        garments = tryon.layer_order([g.garment for g in look.garments if g.garment.category != "accessory"])
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    photo = await repo.default_person_photo(session, user_id)
    betas = list(row.shape_betas or [])
    meshes = []
    for g in garments:
        image = await _own_image_bytes(settings, g.image_url)
        meshes.append(garment_mesh.build_garment_mesh(g.category, g.title, betas, image, list(g.colors or [])))
    try:
        glb = await run_in_threadpool(avatar.make_avatar, settings.avatar_backend, betas, photo.data if photo else None, meshes)
    except avatar.AvatarUnavailable as e:
        raise HTTPException(503, "Your avatar is not available right now.") from e
    return glb


async def _own_image_bytes(settings: Settings, url: str) -> bytes | None:
    """Texture bytes for a garment image, only from data: URLs or this API's own origin (never arbitrary hosts)."""
    if not (url.startswith(("data:", settings.public_api_url.rstrip("/") + "/"))):
        return None
    try:
        return await face_identity.load_image_bytes(url)
    except (httpx.HTTPError, ValueError):
        return None


_FALLBACK_SIGNING_KEY = secrets.token_hex(32)  # per process; set EXPORT_SIGNING_KEY in production


def _signing_key(settings: Settings) -> str:
    return settings.export_signing_key or _FALLBACK_SIGNING_KEY


def _export_with_links(settings: Settings, look_id: str, e: "t.LookExport") -> ExportVersion:
    out = repo.export_out(e)
    if e.status == "ready":
        exp = int(time.time()) + settings.export_url_ttl_seconds
        base = settings.public_api_url.rstrip("/") + f"/looks/{look_id}/export/v{e.version}"
        key = _signing_key(settings)
        out.glbUrl = f"{base}.glb?exp={exp}&sig={look_export.sign(key, look_id, e.version, 'glb', exp)}"
        out.usdzUrl = f"{base}.usdz?exp={exp}&sig={look_export.sign(key, look_id, e.version, 'usdz', exp)}"
        out.expiresAt = exp
    return out


async def _run_export(user_id: uuid.UUID, look_id: str, export_id: uuid.UUID, settings: Settings) -> None:
    """Background job: build the GLB, derive the USDZ, store both on the export row."""
    glb = usdz = None
    error: str | None = None
    async with get_sessionmaker()() as session:
        try:
            look = await repo.get_look(session, user_id, look_id)
            glb = await _look_glb(session, user_id, settings, look)
            usdz = await run_in_threadpool(look_export.glb_to_usdz, glb)
        except HTTPException as e:
            glb = usdz = None
            error = str(e.detail)
        except Exception:
            glb = usdz = None
            error = "The export could not be built."
        await repo.finish_export(session, export_id, glb, usdz, error)


@router.post("/looks/{look_id}/export", response_model=ExportVersion, status_code=202)
async def start_look_export(
    look_id: str,
    background: BackgroundTasks,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> ExportVersion:
    """Queue an AR/VR export (GLB + USDZ) as a new version. Poll ``GET /looks/{id}/export/v{n}``."""
    try:
        row = await repo.start_export(session, user_id, look_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    background.add_task(_run_export, user_id, look_id, row.id, settings)
    return repo.export_out(row)


@router.get("/looks/{look_id}/export", response_model=list[ExportVersion])
async def list_look_exports(
    look_id: str,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> list[ExportVersion]:
    try:
        look = await repo.get_look(session, user_id, look_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    return [_export_with_links(settings, look_id, e) for e in look.exports]


@router.get("/looks/{look_id}/export/v{version}.{fmt}", response_class=Response)
async def download_look_export(
    look_id: str,
    version: int,
    fmt: Literal["glb", "usdz"],
    exp: int,
    sig: str,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Signed, short-lived download. The signature is the only credential (so AR viewers can fetch it)."""
    if not look_export.verify(_signing_key(settings), look_id, version, fmt, exp, sig):
        raise HTTPException(403, "This link has expired or is not valid.")
    try:
        lid = uuid.UUID(look_id)
    except ValueError as e:
        raise HTTPException(404, "Export not found") from e
    row = await session.scalar(
        select(t.LookExport).where(t.LookExport.saved_look_id == lid, t.LookExport.version == version)
    )
    data = None if row is None else (row.glb_data if fmt == "glb" else row.usdz_data)
    if data is None:
        raise HTTPException(404, "Export not found")
    media = "model/gltf-binary" if fmt == "glb" else "model/vnd.usdz+zip"
    return Response(data, media_type=media, headers={"Cache-Control": "private, no-store"})


@router.get("/looks/{look_id}/export/v{version}", response_model=ExportVersion)
async def get_look_export(
    look_id: str,
    version: int,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> ExportVersion:
    try:
        row = await repo.get_export(session, user_id, look_id, version)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    return _export_with_links(settings, look_id, row)


@router.get("/looks/{look_id}", response_model=LookDetail)
async def get_look(
    look_id: str, session: AsyncSession = Depends(get_session), user_id: uuid.UUID = Depends(current_user_id)
) -> LookDetail:
    try:
        return repo.look_detail_out(await repo.get_look(session, user_id, look_id))
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.patch("/looks/{look_id}", response_model=LookDetail)
async def update_look(
    look_id: str,
    body: LookUpdate,
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> LookDetail:
    try:
        return repo.look_detail_out(await repo.update_look(session, user_id, look_id, body))
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.delete("/looks/{look_id}", status_code=204)
async def delete_look(
    look_id: str, session: AsyncSession = Depends(get_session), user_id: uuid.UUID = Depends(current_user_id)
) -> None:
    """Delete a look, its AR/VR exports, and its renders (unless another look uses them)."""
    try:
        await repo.delete_look(session, user_id, look_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.post("/looks/{look_id}/render", response_model=LookDetail)
async def rerender_look(
    look_id: str,
    body: RenderRequest,
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> LookDetail:
    """Render the look's garments again with a new pose and add it to the look."""
    try:
        look = await repo.get_look(session, user_id, look_id)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    garment_ids = [str(g.garment_id) for g in look.garments]
    req = TryOnRequest(personPhotoId="default", garmentIds=garment_ids, pose=body.pose)
    render = await _perform_try_on(session, user_id, settings, req)
    return repo.look_detail_out(await repo.attach_render(session, look, render))


@router.post("/looks", response_model=SavedLook)
async def save_look(
    body: SavedLookIn,
    session: AsyncSession = Depends(get_session),
    user_id: uuid.UUID = Depends(current_user_id),
) -> SavedLook:
    try:
        look = await repo.add_look(session, user_id, body)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
    return repo.look_out(look)


@router.post("/looks/{look_id}/duplicate", response_model=SavedLook, status_code=201)
async def duplicate_look(
    look_id: str, session: AsyncSession = Depends(get_session), user_id: uuid.UUID = Depends(current_user_id)
) -> SavedLook:
    """Copy one of my looks as "<name> (copy)". The copy is private (not shared) and has no exports."""
    try:
        return repo.look_out(await repo.duplicate_look(session, user_id, look_id))
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e


# ---------- sharing a look (TNC-36) ----------


@router.get("/looks/{look_id}/share", response_model=ShareState)
async def get_share(
    look_id: str, session: AsyncSession = Depends(get_session), user_id: uuid.UUID = Depends(current_user_id)
) -> ShareState:
    try:
        return repo.share_out(await repo.get_look(session, user_id, look_id))
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.post("/looks/{look_id}/share", response_model=ShareState)
async def enable_share(
    look_id: str, session: AsyncSession = Depends(get_session), user_id: uuid.UUID = Depends(current_user_id)
) -> ShareState:
    """Turn the private link on (sharing is off by default). Idempotent: the link stays the same."""
    try:
        return repo.share_out(await repo.set_share(session, user_id, look_id, True))
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.delete("/looks/{look_id}/share", response_model=ShareState)
async def revoke_share(
    look_id: str, session: AsyncSession = Depends(get_session), user_id: uuid.UUID = Depends(current_user_id)
) -> ShareState:
    """Revoke the link at any time; a new link gets a new token."""
    try:
        return repo.share_out(await repo.set_share(session, user_id, look_id, False))
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.get("/shared/{token}", response_model=SharedLook)
async def shared_look(token: str, session: AsyncSession = Depends(get_session)) -> SharedLook:
    """Public (no sign-in): the token is the capability. Returns only the render and item links."""
    try:
        return await repo.get_shared_look(session, token)
    except repo.NotFoundError as e:
        raise HTTPException(404, str(e)) from e
