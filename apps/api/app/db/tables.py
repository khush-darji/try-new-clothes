"""SQLAlchemy ORM tables. Every user-owned row cascades on user delete (privacy: delete account = delete all)."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    REAL,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

GARMENT_CATEGORIES = ("top", "bottom", "dress", "outerwear", "shoes", "accessory")
SEASONS = ("summer", "winter", "all")
POSES = ("original", "standing-front", "standing-3q", "walking", "sitting", "custom")
EXPORT_STATUSES = ("pending", "ready", "failed")
OCCASIONS = ("casual", "work", "party", "sport", "formal", "travel")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Base(DeclarativeBase):
    pass


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _user_fk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("users_email_lower_key", func.lower(text("email")), unique=True),
        UniqueConstraint("auth_subject", name="users_auth_subject_key"),
    )

    id: Mapped[uuid.UUID] = _pk()
    # Identity-provider subject (Clerk user id, e.g. "user_2abc..."). NULL for the local dev user.
    auth_subject: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    display_name: Mapped[str | None] = mapped_column(Text)
    # When the user agreed to their photos being processed by our AI providers (TNC-14).
    photo_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class PersonPhoto(Base):
    __tablename__ = "person_photos"
    __table_args__ = (
        Index("person_photos_user_id_idx", "user_id"),
        # At most one default photo per user.
        Index("person_photos_one_default_per_user", "user_id", unique=True, postgresql_where=text("is_default")),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)  # "db" until photos move to GCS
    # Bytes live in Postgres, so deleting a photo or the account removes them (TNC-12).
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    is_default: Mapped[bool] = mapped_column(nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = _created()


class Upload(Base):
    """A garment photo uploaded by the user (TNC-15). Bytes live in Postgres, so deleting the user
    cascades to them; swap for object storage when photos move to GCS (TNC-12)."""

    __tablename__ = "uploads"
    __table_args__ = (
        CheckConstraint("content_type IN ('image/jpeg', 'image/png', 'image/webp')", name="content_type_valid"),
        Index("uploads_user_id_idx", "user_id"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = _created()


class RenderImage(Base):
    """A try-on render returned by the provider, kept in private storage (TNC-19). Bytes live in Postgres,
    so deleting the account removes them; swap for object storage when photos move to GCS (TNC-12)."""

    __tablename__ = "render_images"
    __table_args__ = (
        CheckConstraint("content_type IN ('image/jpeg', 'image/png', 'image/webp')", name="content_type_valid"),
        Index("render_images_user_id_idx", "user_id"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = _created()


class BodyProfile(Base):
    """Locked body measurements: try-on and AR may change pose, never these."""

    __tablename__ = "body_profiles"
    __table_args__ = (
        CheckConstraint("height_cm IS NULL OR height_cm BETWEEN 50 AND 272", name="height_cm_range"),
        CheckConstraint("chest_cm IS NULL OR chest_cm > 0", name="chest_cm_positive"),
        CheckConstraint("waist_cm IS NULL OR waist_cm > 0", name="waist_cm_positive"),
        CheckConstraint("hip_cm IS NULL OR hip_cm > 0", name="hip_cm_positive"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    chest_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    waist_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    hip_cm: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    shape_model_url: Mapped[str | None] = mapped_column(Text)
    # Fitted body shape (TNC-24): SMPL-X betas, system-owned. Refit only when shape_fit_key changes.
    shape_betas: Mapped[list[float] | None] = mapped_column(ARRAY(Float))
    shape_fit_key: Mapped[str | None] = mapped_column(Text)  # hash of default photo + measurements
    shape_method: Mapped[str | None] = mapped_column(Text)
    shape_fitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Garment(Base):
    __tablename__ = "garments"
    __table_args__ = (
        CheckConstraint(_in("category", GARMENT_CATEGORIES), name="category_valid"),
        CheckConstraint(_in("season", SEASONS), name="season_valid"),
        CheckConstraint("price_amount IS NULL OR price_amount >= 0", name="price_non_negative"),
        CheckConstraint(
            "(price_amount IS NULL) = (price_currency IS NULL)", name="price_amount_and_currency_together"
        ),
        Index("garments_user_id_created_at_idx", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    category: Mapped[str] = mapped_column(Text, nullable=False, server_default="top")
    title: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    original_image_url: Mapped[str | None] = mapped_column(Text)  # the photo as uploaded (TNC-17)
    product_url: Mapped[str | None] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(Text)
    price_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_currency: Mapped[str | None] = mapped_column(String(3))
    colors: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'"))
    season: Mapped[str] = mapped_column(Text, nullable=False, server_default="all")
    favourite: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))  # TNC-68
    created_at: Mapped[datetime] = _created()


class TryOnResult(Base):
    __tablename__ = "try_on_results"
    __table_args__ = (
        CheckConstraint(_in("pose", POSES), name="pose_valid"),
        CheckConstraint("makeup IN ('none', 'light')", name="makeup_valid"),
        CheckConstraint("identity_score BETWEEN 0 AND 1", name="identity_score_range"),
        Index("try_on_results_user_id_created_at_idx", "user_id", "created_at"),
        Index("try_on_results_person_photo_id_idx", "person_photo_id"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    person_photo_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("person_photos.id", ondelete="SET NULL")
    )
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    pose: Mapped[str] = mapped_column(Text, nullable=False, server_default="original")
    makeup: Mapped[str] = mapped_column(Text, nullable=False, server_default="none")
    identity_score: Mapped[float] = mapped_column(REAL, nullable=False)
    # The exact request as received, so a render can be reproduced later.
    request: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = _created()

    garments: Mapped[list["TryOnResultGarment"]] = relationship(
        cascade="all, delete-orphan", order_by="TryOnResultGarment.position", lazy="selectin"
    )


class TryOnResultGarment(Base):
    __tablename__ = "try_on_result_garments"
    __table_args__ = (Index("try_on_result_garments_garment_id_idx", "garment_id"),)

    try_on_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("try_on_results.id", ondelete="CASCADE"), primary_key=True
    )
    garment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("garments.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class SavedLook(Base):
    __tablename__ = "saved_looks"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 200", name="name_length"),
        CheckConstraint("occasion IS NULL OR " + _in("occasion", OCCASIONS), name="occasion_valid"),
        Index("saved_looks_user_id_created_at_idx", "user_id", "created_at"),
        UniqueConstraint("share_token", name="saved_looks_share_token_key"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    occasion: Mapped[str | None] = mapped_column(Text)
    # TNC-36: unguessable token of the revocable public link; NULL = not shared (the default).
    share_token: Mapped[str | None] = mapped_column(Text)
    favourite: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))  # TNC-75
    note: Mapped[str | None] = mapped_column(Text)  # TNC-76: private note, never on the shared link
    # Suggestion items the user kept (shape: packages/shared SuggestionItem[]).
    suggestions: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = _created()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    garments: Mapped[list["SavedLookGarment"]] = relationship(
        cascade="all, delete-orphan", order_by="SavedLookGarment.position", lazy="selectin"
    )
    try_ons: Mapped[list["SavedLookTryOn"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    exports: Mapped[list["LookExport"]] = relationship(
        cascade="all, delete-orphan", order_by="LookExport.version.desc()", lazy="selectin"
    )


class SavedLookGarment(Base):
    __tablename__ = "saved_look_garments"
    __table_args__ = (Index("saved_look_garments_garment_id_idx", "garment_id"),)

    saved_look_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("saved_looks.id", ondelete="CASCADE"), primary_key=True
    )
    garment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("garments.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    garment: Mapped["Garment"] = relationship(lazy="selectin")


class SavedLookTryOn(Base):
    __tablename__ = "saved_look_try_ons"
    __table_args__ = (Index("saved_look_try_ons_try_on_result_id_idx", "try_on_result_id"),)

    saved_look_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("saved_looks.id", ondelete="CASCADE"), primary_key=True
    )
    try_on_result_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("try_on_results.id", ondelete="CASCADE"), primary_key=True
    )
    try_on: Mapped["TryOnResult"] = relationship(lazy="selectin")


class LookExport(Base):
    """Versioned AR/VR export assets for a saved look; versions are never overwritten."""

    __tablename__ = "look_exports"
    __table_args__ = (
        CheckConstraint(_in("status", EXPORT_STATUSES), name="status_valid"),
        CheckConstraint("version >= 1", name="version_positive"),
        UniqueConstraint("saved_look_id", "version", name="look_exports_look_version_key"),
    )

    id: Mapped[uuid.UUID] = _pk()
    saved_look_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("saved_looks.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default="pending")
    glb_url: Mapped[str | None] = mapped_column(Text)
    usdz_url: Mapped[str | None] = mapped_column(Text)
    # TNC-39: the export bytes live here (private, never a public URL) and go with the look / the account.
    glb_data: Mapped[bytes | None] = mapped_column(LargeBinary)
    usdz_data: Mapped[bytes | None] = mapped_column(LargeBinary)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class UsageEvent(Base):
    """One try-on or stylist call: kind, outcome, latency and estimated cost. No images, URLs or prompts."""

    __tablename__ = "usage_events"
    __table_args__ = (
        CheckConstraint("kind IN ('try_on', 'suggestions')", name="kind_valid"),
        CheckConstraint("status IN ('ok', 'error')", name="status_valid"),
        Index("usage_events_user_kind_created_idx", "user_id", "kind", "created_at"),
    )

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = _user_fk()
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False, server_default="0")
    created_at: Mapped[datetime] = _created()
