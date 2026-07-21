"""home use: a stock change for pieces taken for use at home

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-28 16:40:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _kinds(kinds: str) -> None:
    with op.batch_alter_table("stock_adjustments", recreate="always") as batch_op:
        batch_op.drop_constraint("adjustment_kind", type_="check")
        batch_op.create_check_constraint("adjustment_kind", f"kind IN ({kinds})")


def upgrade() -> None:
    _kinds("'count', 'add', 'remove', 'home'")


def downgrade() -> None:
    op.execute("UPDATE stock_adjustments SET kind = 'remove' WHERE kind = 'home'")
    _kinds("'count', 'add', 'remove'")
