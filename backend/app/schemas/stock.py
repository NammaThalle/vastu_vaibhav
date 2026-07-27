from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import DeliveryKind, OrderLineKind, OrderSource, SupplierOrderStatus
from app.schemas.catalog import BottleSize
from app.schemas.common import ORMModel, Rupees, ShortText


# Stock

class StockItem(BaseModel):
    catalog_item_id: str
    name: str
    size_ml: int | None
    unit_price: int
    is_active: bool
    in_stock: int
    counted_on: date | None
    received: int
    on_the_way: int = Field(description="Pieces in orders placed but not received yet")
    billed: int
    latest_cost: int | None = Field(description="Unit cost in the latest purchase, after its discounts and charges")
    margin: int | None = Field(description="List price minus latest cost")
    low: bool


class SyncStatus(BaseModel):
    enabled: bool = Field(description="A supplier login is set on the server")
    running: bool
    last_run_at: datetime | None
    last_ok: bool | None
    last_message: str | None
    orders_to_read: int | None = Field(description="While running: order pages this run will read, once the order list is in")
    orders_read: int = Field(description="While running: order pages read so far")


class ToOrder(BaseModel):
    """A remedy promised on approved quotes, against what is on the shelf and on the way."""
    catalog_item_id: str
    name: str
    size_ml: int | None
    needed: int
    in_stock: int
    on_the_way: int
    to_order: int = Field(description="needed minus what is in stock and on the way; 0 when covered")


class StockOverview(BaseModel):
    items: list[StockItem]
    to_order: list[ToOrder] = Field(description="Remedies needed for approved quotes, most to order first")
    low_stock_at: int
    products_to_match: int
    orders_to_review: int
    sync: SyncStatus


class CountLine(BaseModel):
    catalog_item_id: str
    quantity: int = Field(ge=0)


class StockCount(BaseModel):
    adjusted_on: date
    counts: list[CountLine] = Field(min_length=1)


class StockAdjustmentCreate(BaseModel):
    catalog_item_id: str
    kind: Literal["add", "remove", "home"]
    quantity: int = Field(gt=0)
    reason: str | None = Field(default=None, max_length=300)
    adjusted_on: date


# Supplier products

class ProductPart(ORMModel):
    """One catalog item in a supplier product, and how many of it one unit holds."""

    catalog_item_id: str
    quantity: int = Field(default=1, ge=1, le=100)
    name: str | None = None   # filled in on the way out


class SupplierProductOut(ORMModel):
    id: str
    external_ref: str
    name: str
    size_ml: int | None
    parts: list[ProductPart]
    not_for_business: bool
    matched: bool
    suggested_catalog_item_id: str | None = None
    times_ordered: int = 0
    last_cost: int | None = None


class NewCatalogItem(BaseModel):
    name: ShortText
    size_ml: BottleSize | None = None
    unit_price: Rupees


class ProductMatch(BaseModel):
    """Exactly one of: what it holds in catalog items (one remedy, or each remedy of a set),
    a new catalog item, or not for business."""

    parts: list[ProductPart] = Field(default_factory=list, max_length=20)
    new_item: NewCatalogItem | None = None
    not_for_business: bool = False

    @model_validator(mode="after")
    def one_choice(self):
        if sum([bool(self.parts), self.new_item is not None, self.not_for_business]) != 1:
            raise ValueError("Choose one: catalog remedies, a new catalog item, or not for business")
        ids = [part.catalog_item_id for part in self.parts]
        if len(set(ids)) != len(ids):
            raise ValueError("Each remedy goes in once; raise its count instead")
        return self


# Supplier orders

class SupplierOrderLineOut(ORMModel):
    id: str
    kind: OrderLineKind
    description: str
    quantity: int
    unit_cost: int
    amount: int
    product: SupplierProductOut | None


class SupplierDeliveryOut(ORMModel):
    delivery_no: str
    kind: DeliveryKind
    status: str
    delivery_date: date | None


class SupplierOrderSummary(BaseModel):
    id: str
    reference: str
    order_date: date
    status: SupplierOrderStatus
    received_on: date | None
    supplier_name: str
    total: int
    business_cost: int = Field(description="Matched products, after the order's discounts and charges")
    source: OrderSource
    needs_review: str | None
    unmatched_lines: int
    line_count: int


class SupplierOrderDetail(SupplierOrderSummary):
    notes: str | None
    lines: list[SupplierOrderLineOut]
    deliveries: list[SupplierDeliveryOut]


class PastedOrder(BaseModel):
    text: str = Field(min_length=10, max_length=200_000)


class SupplierOrderUpdate(BaseModel):
    status: SupplierOrderStatus | None = None
    received_on: date | None = None
    notes: str | None = None
    review_done: bool | None = Field(default=None, description="Clear the review note once checked")


class OrderLineUpdate(BaseModel):
    quantity: int | None = Field(None, ge=0, description="Product lines: bottles actually kept, e.g. after a return")
    kind: Literal["discount", "charge", "payment"] | None = Field(
        None, description="Other lines: whether the amount lowers cost, raises it, or is only how the order was paid")


class PurchaseLine(BaseModel):
    catalog_item_id: str
    quantity: int = Field(gt=0)
    unit_cost: Rupees


class PurchaseCreate(BaseModel):
    """A purchase from a vendor outside the supplier sync, typed in by hand. Saved as a received order."""
    vendor: ShortText
    purchased_on: date
    reference: ShortText | None = Field(None, description="The vendor's bill number, if there is one")
    lines: list[PurchaseLine] = Field(min_length=1)
