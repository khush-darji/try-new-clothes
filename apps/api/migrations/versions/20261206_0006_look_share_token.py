"""look share token

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06 16:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("saved_looks", sa.Column("share_token", sa.Text(), nullable=True))
    op.create_unique_constraint("saved_looks_share_token_key", "saved_looks", ["share_token"])


def downgrade() -> None:
    op.drop_constraint("saved_looks_share_token_key", "saved_looks", type_="unique")
    op.drop_column("saved_looks", "share_token")
