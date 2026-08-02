"""payment quote: a payment can be marked as an advance for a quote

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-08 12:10:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("payments") as batch_op:
        batch_op.add_column(sa.Column("quote_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_payments_quote_id"), ["quote_id"])
        batch_op.create_foreign_key(batch_op.f("fk_payments_quote_id_quotes"), "quotes", ["quote_id"], ["id"],
                                    ondelete="RESTRICT")


def downgrade() -> None:
    with op.batch_alter_table("payments") as batch_op:
        batch_op.drop_constraint(batch_op.f("fk_payments_quote_id_quotes"), type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_payments_quote_id"))
        batch_op.drop_column("quote_id")
