"""store person photo bytes

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-06 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("person_photos", sa.Column("content_type", sa.Text(), server_default="image/jpeg", nullable=False))
    op.add_column("person_photos", sa.Column("data", sa.LargeBinary(), server_default=sa.text("''::bytea"), nullable=False))
    op.alter_column("person_photos", "content_type", server_default=None)
    op.alter_column("person_photos", "data", server_default=None)


def downgrade() -> None:
    op.drop_column("person_photos", "data")
    op.drop_column("person_photos", "content_type")
