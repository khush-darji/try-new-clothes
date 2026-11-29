"""In-memory store for the scaffold. Replace with Postgres (see docs/architecture.md)."""

from app.models import Garment, SavedLook, TryOnResult

garments: dict[str, Garment] = {}
try_ons: dict[str, TryOnResult] = {}
looks: dict[str, SavedLook] = {}
