"""Devta spellings as on the owner's sheet, and the six inner Devtas the supplier sells

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-08 13:00:00

"""
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (zone code, spelling in the catalog, spelling on the sheet). Supplier product names are the
# supplier's own and are left as they are; the match to the catalog item carries the new name.
RENAMES = [
    ("E2", "PRAJANYA", "PARJANYA"),
    ("E8", "AAKASH", "AKASH"),
    ("W4", "PUSHPADANT", "PUSHPDANT"),
    ("W5", "VARUNA", "VARUN"),
    ("W8", "PAPYAKSHMA", "PAPYAKSHAMA"),
]
# The inner Devtas around Brahma that were not in the catalog yet, 5ml at the usual price.
INNER = ["AAPAHA", "AAPAHAVATSA", "SAVITA", "SAVITRA", "RUDRA", "RAJYAKSHMA"]
PRICE = 1500


def upgrade() -> None:
    bind = op.get_bind()
    for code, old, new in RENAMES:
        bind.execute(sa.text("UPDATE catalog_items SET name = REPLACE(name, :old, :new) WHERE code = :code AND name LIKE :like"),
                     {"old": old, "new": new, "code": code, "like": f"%{old}%"})
    group = bind.execute(sa.text("SELECT id FROM catalog_groups WHERE name = 'Devta Balancers'")).scalar()
    for devta in INNER:
        name = f"{devta} Devta Balancer"
        if bind.execute(sa.text("SELECT 1 FROM catalog_items WHERE name = :n AND size_ml = 5"), {"n": name}).first():
            continue
        bind.execute(sa.text(
            "INSERT INTO catalog_items (id, kind, name, size_ml, unit_price, is_active, group_id) "
            "VALUES (:id, 'remedy', :n, 5, :p, 1, :g)"), {"id": str(uuid4()), "n": name, "p": PRICE, "g": group})


def downgrade() -> None:
    bind = op.get_bind()
    for code, old, new in RENAMES:
        bind.execute(sa.text("UPDATE catalog_items SET name = REPLACE(name, :new, :old) WHERE code = :code AND name LIKE :like"),
                     {"old": old, "new": new, "code": code, "like": f"%{new}%"})
