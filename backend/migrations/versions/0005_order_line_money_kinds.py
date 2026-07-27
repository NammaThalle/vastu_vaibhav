"""order line money kinds: discount, charge and payment instead of extra

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-28 09:10:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

KINDS_NEW = "kind IN ('product', 'discount', 'charge', 'payment')"
KINDS_OLD = "kind IN ('product', 'extra')"
PRODUCT = "(kind = 'product' AND supplier_product_id IS NOT NULL AND quantity >= 0 AND unit_cost >= 0)"


def _drop_checks() -> None:
    with op.batch_alter_table("supplier_order_lines", recreate="always") as batch_op:
        batch_op.drop_constraint("order_line_kind", type_="check")
        batch_op.drop_constraint("product_or_extra", type_="check")


def _add_checks(kinds: str, others: str) -> None:
    with op.batch_alter_table("supplier_order_lines", recreate="always") as batch_op:
        batch_op.create_check_constraint("order_line_kind", kinds)
        batch_op.create_check_constraint("product_or_extra", f"{PRODUCT} OR ({others} AND supplier_product_id IS NULL)")


def upgrade() -> None:
    _drop_checks()
    # Same rule as new orders get (money_line_kind): wallet lines are payments, other negative lines discounts.
    op.execute("UPDATE supplier_order_lines SET kind = 'payment' "
               "WHERE kind = 'extra' AND (lower(description) LIKE '%wallet%' OR lower(description) LIKE '%gift card%')")
    op.execute("UPDATE supplier_order_lines SET kind = 'discount' WHERE kind = 'extra' AND unit_cost < 0")
    op.execute("UPDATE supplier_order_lines SET kind = 'charge' WHERE kind = 'extra'")
    _add_checks(KINDS_NEW, "kind != 'product'")


def downgrade() -> None:
    _drop_checks()
    op.execute("UPDATE supplier_order_lines SET kind = 'extra' WHERE kind != 'product'")
    _add_checks(KINDS_OLD, "kind = 'extra'")
