"""add terms acceptance

Revision ID: b6a4f28c9d71
Revises: cf02a60af8c6
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b6a4f28c9d71'
down_revision: Union[str, Sequence[str], None] = 'cf02a60af8c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('endpoints', sa.Column('terms_version', sa.String(length=32), nullable=True))
    op.add_column('endpoints', sa.Column('terms_accepted_at', sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('endpoints', 'terms_accepted_at')
    op.drop_column('endpoints', 'terms_version')
