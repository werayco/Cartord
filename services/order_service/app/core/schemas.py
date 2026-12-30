from decimal import Decimal
from enum import Enum
from pydantic import BaseModel, Field

class OrderPayload(BaseModel):
    sku: str
    quantity: int = Field(gt=0)


class OrderItemResponse(BaseModel):
    sku: str
    item_name: str
    item_quantity: int
    item_amount: Decimal


class OrderResponse(BaseModel):
    order_id: str
    payment_id: str | None = None

    quantity: int

    unit_price: Decimal | None = None

    total_amount: Decimal

    order_items: list[OrderItemResponse]

    status: str


class Roles(Enum):
    ADMIN = "admin"
    SELLER = "seller"


class OrderStatus(Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    FAILED = "failed"


class OrderStatisticsResponse(BaseModel):
    period: str
    total_orders: int
    total_items: int
    total_revenue: Decimal
    average_order_value: Decimal
    orders_by_status: dict[str, int]


class FailedOrderStatisticsResponse(BaseModel):
    period: str
    failed_orders: int
    failed_items: int
    failed_revenue: Decimal
