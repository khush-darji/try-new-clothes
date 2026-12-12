"""body shape fit (SMPL-X betas stored on the body profile)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-12 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("body_profiles", sa.Column("shape_betas", postgresql.ARRAY(sa.Float()), nullable=True))
    op.add_column("body_profiles", sa.Column("shape_fit_key", sa.Text(), nullable=True))
    op.add_column("body_profiles", sa.Column("shape_method", sa.Text(), nullable=True))
    op.add_column("body_profiles", sa.Column("shape_fitted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("body_profiles", "shape_fitted_at")
    op.drop_column("body_profiles", "shape_method")
    op.drop_column("body_profiles", "shape_fit_key")
    op.drop_column("body_profiles", "shape_betas")
