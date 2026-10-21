"""allow null product description

Revision ID: 2021f445ab0c
Revises: c67d87d4d330
Create Date: 2026-10-20 16:41:43.664524

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "2021f445ab0c"
down_revision: str | None = "c67d87d4d330"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "products",
        "description",
        existing_type=sa.Text(),
        nullable=True,
    )


def downgrade() -> None:
    op.execute("UPDATE products SET description = '' WHERE description IS NULL")
    op.alter_column(
        "products",
        "description",
        existing_type=sa.Text(),
        nullable=False,
    )
