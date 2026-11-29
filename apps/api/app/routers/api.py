from fastapi import APIRouter, Depends, HTTPException

from app import store
from app.config import Settings, get_settings
from app.models import (
    Garment,
    GarmentSource,
    OutfitSuggestions,
    SavedLook,
    SavedLookIn,
    SuggestRequest,
    TryOnRequest,
    TryOnResult,
)
from app.services import garment_ingest, stylist, tryon

router = APIRouter()


@router.post("/garments", response_model=Garment)
async def create_garment(source: GarmentSource) -> Garment:
    try:
        garment = await garment_ingest.ingest(source)
    except Exception as e:
        raise HTTPException(422, str(e)) from e
    store.garments[garment.id] = garment
    return garment


@router.post("/try-on", response_model=TryOnResult)
async def try_on(req: TryOnRequest, settings: Settings = Depends(get_settings)) -> TryOnResult:
    garments = [store.garments[g] for g in req.garmentIds if g in store.garments]
    if not garments:
        raise HTTPException(404, "Unknown garment id(s)")
    # TODO(TNC): resolve personPhotoId from the user's photo library.
    person_url = garments[0].imageUrl
    image_url = await tryon.get_provider(settings).render(person_url, garments, req)
    score = await tryon.identity_score(person_url, image_url)
    if score < settings.identity_threshold:
        raise HTTPException(409, "Render changed the face too much; retrying with a stronger face lock is required")
    result = TryOnResult(imageUrl=image_url, request=req, identityScore=score)
    store.try_ons[result.id] = result
    return result


@router.post("/suggestions", response_model=OutfitSuggestions)
async def suggestions(req: SuggestRequest, settings: Settings = Depends(get_settings)) -> OutfitSuggestions:
    garment = store.garments.get(req.garmentId)
    if not garment:
        raise HTTPException(404, "Unknown garment id")
    return await stylist.suggest(garment, settings)


@router.get("/looks", response_model=list[SavedLook])
async def list_looks() -> list[SavedLook]:
    return list(store.looks.values())


@router.post("/looks", response_model=SavedLook)
async def save_look(body: SavedLookIn) -> SavedLook:
    look = SavedLook(**body.model_dump())
    store.looks[look.id] = look
    return look
