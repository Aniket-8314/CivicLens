"""add withdrawn issue status

Revision ID: a1b2c3d4e5f6
Revises: 65211f9afb35
Create Date: 2026-12-30 21:20:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, Sequence[str], None] = "65211f9afb35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE issuestatus ADD VALUE IF NOT EXISTS 'WITHDRAWN'")


def downgrade() -> None:
    # PostgreSQL does not support dropping individual enum values safely in-place.
    pass
