from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import ItemKind
from app.schemas.common import ORMModel, Rupees, ShortText

BottleSize = Literal[5, 15]


class CatalogGroupIn(BaseModel):
    name: ShortText
    printed_name: str | None = Field(default=None, max_length=100,
                                     description="Prints its items as one line under this name; empty prints each "
                                                 "item's own name")


class CatalogGroupOut(ORMModel):
    id: str
    name: str
    printed_name: str | None
    position: int


class CatalogItemCreate(BaseModel):
    kind: ItemKind
    name: ShortText
    size_ml: BottleSize | None = None
    unit_price: Rupees
    group_id: str | None = None
    code: str | None = Field(default=None, max_length=10)

    @model_validator(mode="after")
    def size_matches_kind(self):
        # Remedies come in a 5ml bottle unless told otherwise; an explicit null means
        # the remedy is sold per piece.
        if self.kind == ItemKind.REMEDY and "size_ml" not in self.model_fields_set:
            self.size_ml = 5
        if self.kind == ItemKind.SERVICE and self.size_ml is not None:
            raise ValueError("Services have no bottle size")
        return self


class CatalogItemUpdate(BaseModel):
    name: ShortText | None = None
    unit_price: Rupees | None = None
    is_active: bool | None = None
    group_id: str | None = None
    code: str | None = Field(default=None, max_length=10, description="Empty clears it")


class CatalogItemOut(ORMModel):
    id: str
    kind: ItemKind
    name: str
    size_ml: int | None
    unit_price: int
    is_active: bool
    group_id: str | None
    code: str | None
    in_use: bool = Field(False, description="On a charge, bill, quote or stock count, so it can be hidden but not deleted")


class ItemUse(BaseModel):
    """One charge for a catalog item, with where it went."""
    charge_id: str
    charge_date: date
    client_id: str
    client_name: str
    property_id: str
    property_label: str
    quantity: int
    unit_price: int
    note: str | None
    voided: bool
    earned: int | None = Field(description="Price on this line minus the cost on its date, times quantity; "
                                           "None when voided or bought before any recorded purchase")


class HomeUse(BaseModel):
    """Pieces taken for use at home: out of stock, not a sale, valued at cost."""
    adjustment_id: str
    adjusted_on: date
    quantity: int
    note: str | None
    cost: int | None = Field(description="Cost on that date times quantity; None before any recorded purchase")


class ItemUsage(BaseModel):
    item: CatalogItemOut
    total_quantity: int = Field(description="Units on charges that are not voided")
    property_count: int = Field(description="Properties with at least one charge that is not voided")
    uses: list[ItemUse] = Field(description="Newest first, voided charges included")
    home_uses: list[HomeUse] = Field(description="Taken for use at home, newest first")
