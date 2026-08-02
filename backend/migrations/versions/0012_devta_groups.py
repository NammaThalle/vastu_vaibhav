"""split the Devta Balancers group into Golden Devta, Major Devata and the rest

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-07 14:10:00

"""
import re
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# All three print as "Devta Balancer", so bills and the consultation report read as before.
GOLDEN = ("Golden Devata Balancers", ["N8", "E1", "W1", "S8"])        # Diti, Shikhi, Pitra, Mrigha
MAJOR = ("Major Devata Balancers", ["BRAHMA", "BHUDHAR", "AARYAMA", "VIVASWAN", "MITRA"])
REST = "Devta Balancers"
CODE = re.compile(r"\(([NESW]\d{1,2})\)")   # "SOMA Devta (N5) Balancer"


def upgrade() -> None:
    bind = op.get_bind()
    # Devtas added in the app after migration 0011 have their zone code in the name only.
    for item_id, name in bind.execute(sa.text("SELECT id, name FROM catalog_items WHERE code IS NULL")).all():
        found = CODE.search(name)
        if found:
            bind.execute(sa.text("UPDATE catalog_items SET code = :c WHERE id = :id"), {"c": found.group(1), "id": item_id})
    rest = bind.execute(sa.text("SELECT id, position FROM catalog_groups WHERE name = :n"), {"n": REST}).first()
    if rest is None:
        return
    rest_id, position = rest
    printed = bind.execute(sa.text("SELECT printed_name FROM catalog_groups WHERE id = :id"), {"id": rest_id}).scalar()
    # Make room just above the rest, so the order reads Golden, Major, then the other Devtas.
    bind.execute(sa.text("UPDATE catalog_groups SET position = position + 2 WHERE position >= :p"), {"p": position})
    golden_id, major_id = str(uuid4()), str(uuid4())
    for group_id, (name, _), place in ((golden_id, GOLDEN, position), (major_id, MAJOR, position + 1)):
        bind.execute(sa.text("INSERT INTO catalog_groups (id, name, printed_name, position) VALUES (:id, :n, :p, :pos)"),
                     {"id": group_id, "n": name, "p": printed, "pos": place})
    for code in GOLDEN[1]:
        bind.execute(sa.text("UPDATE catalog_items SET group_id = :g WHERE group_id = :r AND code = :c"),
                     {"g": golden_id, "r": rest_id, "c": code})
    for devta in MAJOR[1]:
        bind.execute(sa.text("UPDATE catalog_items SET group_id = :g WHERE group_id = :r AND name LIKE :n"),
                     {"g": major_id, "r": rest_id, "n": f"{devta} Devta Balancer"})


def downgrade() -> None:
    bind = op.get_bind()
    rest_id = bind.execute(sa.text("SELECT id FROM catalog_groups WHERE name = :n"), {"n": REST}).scalar()
    if rest_id is None:
        return
    for name in (GOLDEN[0], MAJOR[0]):
        bind.execute(sa.text("UPDATE catalog_items SET group_id = :r WHERE group_id = "
                             "(SELECT id FROM catalog_groups WHERE name = :n)"), {"r": rest_id, "n": name})
        bind.execute(sa.text("DELETE FROM catalog_groups WHERE name = :n"), {"n": name})
