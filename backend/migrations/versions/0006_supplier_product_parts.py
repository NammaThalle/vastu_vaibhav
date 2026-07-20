"""supplier product parts: a product holds one catalog item, or several for a set

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-28 13:20:00

"""
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "supplier_product_parts",
        sa.Column("supplier_product_id", sa.String(length=36), nullable=False),
        sa.Column("catalog_item_id", sa.String(length=36), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_supplier_product_parts_quantity_positive")),
        sa.ForeignKeyConstraint(["catalog_item_id"], ["catalog_items.id"], ondelete="RESTRICT",
                                name=op.f("fk_supplier_product_parts_catalog_item_id_catalog_items")),
        sa.ForeignKeyConstraint(["supplier_product_id"], ["supplier_products.id"], ondelete="CASCADE",
                                name=op.f("fk_supplier_product_parts_supplier_product_id_supplier_products")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supplier_product_parts")),
        sa.UniqueConstraint("supplier_product_id", "catalog_item_id",
                            name=op.f("uq_supplier_product_parts_supplier_product_id_catalog_item_id")),
    )
    with op.batch_alter_table("supplier_product_parts") as batch_op:
        batch_op.create_index(batch_op.f("ix_supplier_product_parts_supplier_product_id"), ["supplier_product_id"])
        batch_op.create_index(batch_op.f("ix_supplier_product_parts_catalog_item_id"), ["catalog_item_id"])

    # Every existing match becomes a product of one part.
    bind = op.get_bind()
    matches = bind.execute(sa.text(
        "SELECT id, catalog_item_id FROM supplier_products WHERE catalog_item_id IS NOT NULL")).all()
    for product_id, item_id in matches:
        bind.execute(sa.text(
            "INSERT INTO supplier_product_parts (id, supplier_product_id, catalog_item_id, position, quantity) "
            "VALUES (:id, :product, :item, 1, 1)"), {"id": str(uuid4()), "product": product_id, "item": item_id})

    with op.batch_alter_table("supplier_products", recreate="always") as batch_op:
        batch_op.drop_constraint("one_choice", type_="check")
        batch_op.drop_constraint("fk_supplier_products_catalog_item_id_catalog_items", type_="foreignkey")
        batch_op.drop_column("catalog_item_id")


def downgrade() -> None:
    with op.batch_alter_table("supplier_products", recreate="always") as batch_op:
        batch_op.add_column(sa.Column("catalog_item_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key("fk_supplier_products_catalog_item_id_catalog_items", "catalog_items",
                                    ["catalog_item_id"], ["id"], ondelete="RESTRICT")
        batch_op.create_check_constraint("one_choice", "NOT (not_for_business AND catalog_item_id IS NOT NULL)")
    # Only single-item matches fit the old column; sets go back to waiting for a match.
    op.execute(
        "UPDATE supplier_products SET catalog_item_id = (SELECT catalog_item_id FROM supplier_product_parts p "
        "WHERE p.supplier_product_id = supplier_products.id) "
        "WHERE (SELECT count(*) FROM supplier_product_parts p WHERE p.supplier_product_id = supplier_products.id) = 1")
    op.drop_table("supplier_product_parts")
