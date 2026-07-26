"""catalog item code: a Devta's zone code (E1), for the consultation report

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-30 19:05:00

"""
import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CODE = re.compile(r"\(([NESW]\d{1,2})\)")   # "SHIKHI Devta (E1) Balancer"


def upgrade() -> None:
    with op.batch_alter_table("catalog_items") as batch_op:
        batch_op.add_column(sa.Column("code", sa.String(length=10), nullable=True))
    bind = op.get_bind()
    for item_id, name in bind.execute(sa.text("SELECT id, name FROM catalog_items")).all():
        found = CODE.search(name)
        if found:
            bind.execute(sa.text("UPDATE catalog_items SET code = :c WHERE id = :id"), {"c": found.group(1), "id": item_id})


def downgrade() -> None:
    with op.batch_alter_table("catalog_items") as batch_op:
        batch_op.drop_column("code")
