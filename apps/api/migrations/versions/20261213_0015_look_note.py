"""saved look private note (TNC-76)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-13 03:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("saved_looks", sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("saved_looks", "note")
