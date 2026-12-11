"""garment original image (background-removed cut-outs keep the upload)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-11 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("garments", sa.Column("original_image_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("garments", "original_image_url")
