from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Code = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9-]{0,31}$")]
Quantity = Annotated[int, Field(strict=True, ge=1, le=9999)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Product(Model):
    sku: Code
    name: str
    aliases: list[str]
    price_minor: Annotated[int, Field(ge=0)]
    available: Annotated[int, Field(ge=0)]


class Customer(Model):
    code: Code
    name: str


class Catalog(Model):
    customers: list[Customer]
    products: list[Product]


class Line(Model):
    sku: Code
    qty: Quantity


class Extraction(Model):
    items: list[Line] = Field(max_length=25)
    unresolved: list[Annotated[str, Field(min_length=1, max_length=2400)]] = Field(max_length=25)


class Intake(Model):
    customer_code: Code
    text: str = Field(min_length=1, max_length=2400)
    comment: str = Field(default="", max_length=200)


class Draft(Model):
    customer_code: Code
    items: list[Line] = Field(min_length=1, max_length=25)
    comment: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def unique_skus(self):
        if len({line.sku for line in self.items}) != len(self.items):
            raise ValueError("SKU must be unique")
        return self


class Preview(Model):
    draft: Draft | None
    recognized: list[Line]
    unresolved: list[str]


class Receipt(Model):
    order_number: str
    status: Literal["draft"]
    replayed: bool


class ErrorDetail(Model):
    code: str
    message: str


class ErrorEnvelope(Model):
    error: ErrorDetail


class DemoError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
