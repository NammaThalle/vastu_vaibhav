from datetime import date
from typing import Any

from pydantic import BaseModel


class ReportColumn(BaseModel):
    key: str
    label: str
    kind: str   # text, date, money or int


class ReportOut(BaseModel):
    name: str
    title: str
    start: date
    end: date
    columns: list[ReportColumn]
    rows: list[dict[str, Any]]
    totals: dict[str, Any]
    notes: list[str]
