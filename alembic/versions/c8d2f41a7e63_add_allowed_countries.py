"""add allowed countries

Revision ID: c8d2f41a7e63
Revises: b6a4f28c9d71
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8d2f41a7e63'
down_revision: Union[str, Sequence[str], None] = 'b6a4f28c9d71'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('endpoints', sa.Column('allowed_countries', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('endpoints', 'allowed_countries')
