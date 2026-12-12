import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from datetime import date
from typing import Literal
from pydantic import BaseModel, Field


@dataclass(slots=True)
class OrderLine:
    line_no: int | None = None
    qty: int | None = None
    uom: str | None = None
    price: Decimal | None = None
    item: str | None = None
    description: str | None = None

    def extended_value(self) -> Decimal:
        """Calculate the extended value of the order line."""
        return self.qty * self.price


@dataclass(slots=True)
class Address:
    name: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    zip: str | None = None


@dataclass(slots=True)
class Order:
    po_number: str | None = None
    po_date: date | None = None
    ship_to: Address = field(default_factory=Address)
    lines: list[OrderLine] = field(default_factory=list)
    guid: str = field(default_factory=lambda: f"GU_{uuid.uuid4()}")
    declared_line_count: int | None = None


class Finding(BaseModel):
    line_no: int | None = Field(
        description="PO1 line number the finding is about; null for the order header"
    )
    severity: Literal["low", "medium", "high"]
    message: str


class OrderReview(BaseModel):
    summary: str
    findings: list[Finding]
