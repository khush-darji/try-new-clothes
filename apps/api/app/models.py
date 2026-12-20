"""Pydantic mirrors of packages/shared/src/schemas.ts. Keep both in sync."""

from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel as _PydanticBase
from pydantic import ConfigDict, Field, HttpUrl, field_validator, model_validator

GarmentCategory = Literal["top", "bottom", "dress", "outerwear", "shoes", "accessory"]
Season = Literal["summer", "winter", "spring", "autumn", "all"]
Pose = Literal["original", "standing-front", "standing-3q", "walking", "sitting", "custom"]
SuggestionKind = Literal["bottom", "top", "outerwear", "shoes", "accessory", "hairstyle", "full-outfit"]


class BaseModel(_PydanticBase):
    """Base for API models. In response (serialization) schemas, fields with defaults are always
    present, so OpenAPI marks them required; this keeps the TS contract check strict."""

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


def _id() -> str:
    return uuid4().hex


def _now() -> str:
    return datetime.now(UTC).isoformat()


class GarmentSourceUpload(BaseModel):
    """A garment photo: either one the user uploaded (`uploadId`, from POST /uploads) or a plain image URL."""

    kind: Literal["upload"]
    imageUrl: HttpUrl | None = None
    uploadId: str | None = None

    @model_validator(mode="after")
    def _exactly_one_image(self) -> "GarmentSourceUpload":
        if (self.imageUrl is None) == (self.uploadId is None):
            raise ValueError("Send exactly one of imageUrl or uploadId")
        return self


class PersonPhoto(BaseModel):
    """One of the user's own photos used for try-on (TNC-12)."""

    id: str
    imageUrl: str
    isDefault: bool
    createdAt: str


class UploadResult(BaseModel):
    id: str
    imageUrl: str


class GarmentSourceLink(BaseModel):
    kind: Literal["link"]
    productUrl: HttpUrl


GarmentSource = GarmentSourceUpload | GarmentSourceLink


class Price(BaseModel):
    amount: float
    currency: str


GarmentSeason = Literal["summer", "winter", "all"]


class WardrobeSummary(BaseModel):
    """TNC-71: how big my wardrobe is."""

    total: int
    favourites: int
    byCategory: dict[str, int]


class Garment(BaseModel):
    id: str = Field(default_factory=_id)
    category: GarmentCategory = "top"
    season: GarmentSeason = "all"
    title: str | None = None
    imageUrl: str
    originalImageUrl: str | None = None  # set when imageUrl is a background-free cut-out (TNC-17)
    productUrl: str | None = None
    brand: str | None = None
    price: Price | None = None
    colors: list[str] = []
    favourite: bool = False  # starred by the user (TNC-68)


class TryOnRequest(BaseModel):
    personPhotoId: str
    garmentIds: list[str] = Field(min_length=1, max_length=3)
    pose: Pose = "original"
    makeup: Literal["none", "light"] = "none"


class HairstylePreviewRequest(BaseModel):
    """TNC-32: preview a suggested hairstyle on my photo. Only the hair changes; the face stays."""

    personPhotoId: str
    hairstyle: str = Field(min_length=1, max_length=80)


class HairstylePreview(BaseModel):
    hairstyle: str
    imageUrl: str  # the photo with the new hairstyle
    originalImageUrl: str  # my unedited photo, for the original/new toggle
    identityScore: float = Field(ge=0, le=1)


class TryOnResult(BaseModel):
    id: str = Field(default_factory=_id)
    imageUrl: str
    request: TryOnRequest
    identityScore: float = Field(ge=0, le=1)
    createdAt: str = Field(default_factory=_now)


class Link(BaseModel):
    label: str
    url: str


class Product(BaseModel):
    """A real product found for a suggestion (TNC-29)."""

    title: str
    imageUrl: str | None = None
    price: float | None = None
    currency: str
    url: str
    retailer: str | None = None


class SuggestionItem(BaseModel):
    kind: SuggestionKind
    title: str
    reason: str
    season: Season
    colors: list[str]
    links: list[Link]
    # TNC-29: 0-3 real products; the search link in `links` stays as the fallback when empty.
    products: list[Product] = []
    # Hairstyle cards show a reference image (TNC-30).
    referenceImageUrl: str | None = None
    # TNC-33: set when the piece is already in the user's wardrobe ("You own this").
    ownedGarmentId: str | None = None


class OutfitSuggestions(BaseModel):
    anchorGarmentId: str
    items: list[SuggestionItem]


SuggestMode = Literal["shop", "mixed", "wardrobe"]


class SuggestRequest(BaseModel):
    garmentId: str
    # TNC-33: "shop" = new items only (default), "mixed" = wardrobe pieces first, "wardrobe" = only what I own.
    mode: SuggestMode = "shop"
    # TNC-29: product filters. Region (ISO country) picks the shop market/currency; budget is in that currency.
    region: str | None = Field(default=None, max_length=2)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    budgetMin: float | None = Field(default=None, ge=0)
    budgetMax: float | None = Field(default=None, ge=0)


class SuggestionTryOnRequest(BaseModel):
    """TNC-31: render a suggested piece together with the pieces already being tried on."""

    garmentIds: list[str] = Field(min_length=1, max_length=2)
    suggestion: SuggestionItem
    pose: Pose = "original"
    makeup: Literal["none", "light"] = "none"


class SuggestionTryOnResult(BaseModel):
    garment: Garment
    result: TryOnResult


LookExportStatus = Literal["pending", "ready", "failed"]


class LookExport(BaseModel):
    glbUrl: str | None = None
    usdzUrl: str | None = None
    status: LookExportStatus = "pending"


class ExportVersion(BaseModel):
    """One AR/VR export of a look (TNC-39). The URLs are short-lived signed links, set once ready."""

    version: int
    status: Literal["pending", "ready", "failed"]
    glbUrl: str | None = None
    usdzUrl: str | None = None
    expiresAt: int | None = None
    error: str | None = None


Occasion = Literal["casual", "work", "party", "sport", "formal", "travel"]


class SavedLookIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    garmentIds: list[str]
    tryOnResultIds: list[str]
    suggestions: list[SuggestionItem] = []
    export: LookExport | None = None
    occasion: Occasion | None = None


class SavedLook(SavedLookIn):
    id: str = Field(default_factory=_id)
    createdAt: str = Field(default_factory=_now)
    # Derived for the gallery (TNC-35): latest render, and the season the outfit suits.
    thumbnailUrl: str | None = None
    season: Literal["summer", "winter", "all"] = "all"
    favourite: bool = False  # starred by the user (TNC-75)
    note: str | None = None  # private note (TNC-76)


class LooksSummary(BaseModel):
    """TNC-78: how big my saved-looks collection is."""

    total: int
    favourites: int
    bySeason: dict[str, int]
    byOccasion: dict[str, int] = {}  # TNC-79: only occasions I have looks for


class LookUpdate(BaseModel):
    """Rename a look or set its occasion. Only provided fields change."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    occasion: Occasion | None = None
    favourite: bool | None = None
    note: str | None = Field(default=None, max_length=500)  # "" clears it (TNC-76)


class ShareState(BaseModel):
    """TNC-36: whether a look has a public link. `path` is the web path to append to the site origin."""

    enabled: bool = False
    token: str | None = None
    path: str | None = None


class SharedItem(BaseModel):
    title: str | None = None
    category: GarmentCategory
    brand: str | None = None
    price: Price | None = None
    productUrl: str | None = None


class SharedLook(BaseModel):
    """What the public link shows: the look name, its latest render and item links. Nothing else."""

    name: str
    occasion: Occasion | None = None
    season: Literal["summer", "winter", "all"] = "all"
    imageUrl: str | None = None
    items: list[SharedItem]


class RenderRequest(BaseModel):
    pose: Pose = "original"


class LookDetail(BaseModel):
    """Everything the look page shows: the look, its items (with shop links) and every render."""

    look: SavedLook
    garments: list[Garment]
    tryOns: list[TryOnResult]


class Me(BaseModel):
    id: str
    email: str | None
    authMode: Literal["dev", "clerk"]
    # ISO timestamp when the user consented to photo processing; null = not yet (or withdrawn).
    photoConsentAt: str | None


class UsageKind(BaseModel):
    usedLastHour: int
    limitPerHour: int
    callsToday: int
    failuresToday: int
    avgLatencyMs: int
    costTodayUsd: float


class Usage(BaseModel):
    """My try-on and stylist usage and rate limits (TNC-42)."""

    tryOn: UsageKind
    suggestions: UsageKind


class UsageDay(BaseModel):
    date: str
    kind: Literal["try_on", "suggestions"]
    calls: int
    failures: int
    failureRate: float
    avgLatencyMs: int
    p95LatencyMs: int
    costUsd: float


class UsageReport(BaseModel):
    """Operator dashboard: all users' try-on and stylist calls per day (TNC-42)."""

    days: list[UsageDay]


# ---------- body profile (TNC-13) ----------
# Ranges are sanity limits for human measurements in centimetres.


class BodyMeasurements(BaseModel):
    chestCm: float | None = Field(default=None, ge=30, le=300)
    waistCm: float | None = Field(default=None, ge=30, le=300)
    hipCm: float | None = Field(default=None, ge=30, le=300)


class BodyProfileIn(BaseModel):
    """What the user may edit. Everything is optional."""

    heightCm: float | None = Field(default=None, ge=50, le=272)
    measurements: BodyMeasurements = Field(default_factory=BodyMeasurements)


class BodyShape(BaseModel):
    """Fitted SMPL-X shape (TNC-24). Read-only for users and for every later pipeline step."""

    betas: list[float]
    method: str
    fittedAt: str
    # True when the default photo or measurements changed since the fit; call POST /me/body-profile/fit.
    stale: bool = False


class BodyProfile(BodyProfileIn):
    """Locked body data used by try-on and AR: pose may change, these values never do."""

    # Set by the system from the user's photos (SMPL-X fit, TNC-24); never editable by the user.
    shapeModelUrl: str | None = None
    shape: BodyShape | None = None
    updatedAt: str | None = None


class GarmentUpdate(BaseModel):
    """User corrections to detected values (TNC-18). Only provided fields change."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: GarmentCategory | None = None
    season: GarmentSeason | None = None
    colors: list[str] | None = Field(default=None, max_length=3)
    favourite: bool | None = None
    brand: str | None = Field(default=None, min_length=1, max_length=120)  # TNC-69

    @field_validator("title", "brand")
    @classmethod
    def _not_blank(cls, v: str | None) -> str | None:
        """Names are trimmed; a blank name or brand is rejected (TNC-69)."""
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v
