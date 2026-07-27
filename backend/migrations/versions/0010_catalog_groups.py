"""catalog groups: families of items, and how they print on client documents

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-30 17:20:00

"""
import re
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Starting groups, in catalog order, with the name they print as (None prints each item's own
# name). Remedies are placed by their names; anything else lands in the last group, and every
# item can be moved in the app.
GROUPS = [
    ("Devta Balancers", "Devta Balancer"),
    ("Direction Balancers", "Direction Balancer"),
    ("Element Balancers and Enhancers", "Element Balancer"),
    ("Blockers", None),
    ("Oils and Enhancers", None),
    ("Yantras and Devices", None),
]


def group_of(name: str) -> str:
    if "devta" in name.lower() or "devata" in name.lower():
        return "Devta Balancers"
    if re.match(r"(north|south|east|west)\b", name.lower()) and "balancer" in name.lower():
        return "Direction Balancers"
    if "element" in name.lower():
        return "Element Balancers and Enhancers"
    if "blocker" in name.lower():
        return "Blockers"
    if re.search(r"\b(oil|enhancer|opener|spray|rollon)\b", name.lower()):
        return "Oils and Enhancers"
    return "Yantras and Devices"


def upgrade() -> None:
    op.create_table(
        "catalog_groups",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("printed_name", sa.String(length=100), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_catalog_groups")),
        sa.UniqueConstraint("name", name=op.f("uq_catalog_groups_name")),
    )
    with op.batch_alter_table("catalog_items") as batch_op:
        batch_op.add_column(sa.Column("group_id", sa.String(length=36), nullable=True))
        batch_op.create_index(batch_op.f("ix_catalog_items_group_id"), ["group_id"])
        batch_op.create_foreign_key(batch_op.f("fk_catalog_items_group_id_catalog_groups"), "catalog_groups",
                                    ["group_id"], ["id"], ondelete="RESTRICT")
    with op.batch_alter_table("bill_lines") as batch_op:
        batch_op.add_column(sa.Column("printed_as", sa.String(length=300), nullable=True))

    bind = op.get_bind()
    ids = {}
    for position, (name, printed) in enumerate(GROUPS, start=1):
        ids[name] = str(uuid4())
        bind.execute(sa.text("INSERT INTO catalog_groups (id, name, printed_name, position) VALUES (:id, :n, :p, :pos)"),
                     {"id": ids[name], "n": name, "p": printed, "pos": position})
    for item_id, name in bind.execute(sa.text("SELECT id, name FROM catalog_items WHERE kind = 'remedy'")).all():
        bind.execute(sa.text("UPDATE catalog_items SET group_id = :g WHERE id = :id"),
                     {"g": ids[group_of(name)], "id": item_id})


def downgrade() -> None:
    with op.batch_alter_table("bill_lines") as batch_op:
        batch_op.drop_column("printed_as")
    with op.batch_alter_table("catalog_items") as batch_op:
        batch_op.drop_constraint(batch_op.f("fk_catalog_items_group_id_catalog_groups"), type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_catalog_items_group_id"))
        batch_op.drop_column("group_id")
    op.drop_table("catalog_groups")
