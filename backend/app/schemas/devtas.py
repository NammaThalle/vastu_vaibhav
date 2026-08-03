from pydantic import BaseModel, Field


class DevtaItem(BaseModel):
    catalog_item_id: str
    name: str
    size_ml: int | None
    unit_price: int
    in_stock: int
    low: bool


class DevtaPosition(BaseModel):
    key: str
    name: str
    ring: str = Field(description="centre, inner or outer")
    code: str | None = Field(description="Zone code of an outer position, like E2")
    direction: str
    start: float = Field(description="Bearing in degrees, clockwise from North")
    end: float
    items: list[DevtaItem] = Field(description="The remedies in the catalog for this Devta, one per size")
