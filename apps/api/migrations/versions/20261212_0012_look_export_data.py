"""look export bytes and error (TNC-39)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-12 14:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("look_exports", sa.Column("glb_data", sa.LargeBinary(), nullable=True))
    op.add_column("look_exports", sa.Column("usdz_data", sa.LargeBinary(), nullable=True))
    op.add_column("look_exports", sa.Column("error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("look_exports", "error")
    op.drop_column("look_exports", "usdz_data")
    op.drop_column("look_exports", "glb_data")
