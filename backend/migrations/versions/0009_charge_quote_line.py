"""charge quote line: charges remember the quote line they were billed from

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-30 15:30:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("charges") as batch_op:
        batch_op.add_column(sa.Column("quote_line_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_charges_quote_line_id"), ["quote_line_id"])
        batch_op.create_foreign_key(batch_op.f("fk_charges_quote_line_id_quote_lines"), "quote_lines",
                                    ["quote_line_id"], ["id"], ondelete="RESTRICT")


def downgrade() -> None:
    with op.batch_alter_table("charges") as batch_op:
        batch_op.drop_constraint(batch_op.f("fk_charges_quote_line_id_quote_lines"), type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_charges_quote_line_id"))
        batch_op.drop_column("quote_line_id")
