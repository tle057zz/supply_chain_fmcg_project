"""Response models for the API."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, PlainSerializer


def _decimal_json(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


JsonDecimal = Annotated[
    Decimal,
    PlainSerializer(_decimal_json, return_type=str, when_used="json"),
]


class ShellStatus(BaseModel):
    service: str
    status: str


class SessionStatus(BaseModel):
    authenticated: bool


class HealthStatus(BaseModel):
    status: str
    database: str
    snapshot_at: datetime | None = None


class KpiTotals(BaseModel):
    orders: int
    units: int
    revenue: JsonDecimal
    profit: JsonDecimal
    outcome_count: int
    late_count: int
    late_shipping_rate: JsonDecimal | None = None


class KpiSlice(BaseModel):
    market: str
    shipping_mode: str
    orders: int
    units: int
    revenue: JsonDecimal
    profit: JsonDecimal
    outcome_count: int
    late_count: int
    late_shipping_rate: JsonDecimal | None = None


class KpiResponse(BaseModel):
    snapshot_at: datetime
    run_id: int
    silver_fingerprint: str
    market: str | None = None
    shipping_mode: str | None = None
    totals: KpiTotals
    slices: list[KpiSlice]


class OrderSummary(BaseModel):
    order_id: int
    order_date: date
    customer_id: int | None = None
    order_status: str | None = None
    shipping_mode: str | None = None
    market: str | None = None
    order_region: str | None = None
    order_country: str | None = None
    item_count: int
    units: int
    revenue: JsonDecimal
    profit: JsonDecimal
    days_for_shipment_scheduled: int | None = None
    source_batch_id: str | None = None


class OrderListResponse(BaseModel):
    snapshot_at: datetime
    total: int
    limit: int
    offset: int
    orders: list[OrderSummary]


class OrderItem(BaseModel):
    order_item_id: int
    product_card_id: int | None = None
    shipping_mode: str | None = None
    order_item_quantity: int | None = None
    order_item_total: JsonDecimal | None = None
    order_profit: JsonDecimal | None = None
    sales: JsonDecimal | None = None
    days_for_shipment_scheduled: int | None = None
    source_batch_id: str


class ShippingOutcome(BaseModel):
    order_item_id: int
    shipping_date: date | None = None
    shipping_mode: str | None = None
    days_for_shipment_scheduled: int | None = None
    days_for_shipping_real: int | None = None
    delivery_status: str | None = None
    late_delivery_risk: bool | None = None
    source_batch_id: str


class OrderDetailResponse(BaseModel):
    snapshot_at: datetime
    order: OrderSummary
    items: list[OrderItem]
    outcomes: list[ShippingOutcome]


class PipelineStage(BaseModel):
    name: str
    status: str
    exit_code: int | None = None


class PipelineRun(BaseModel):
    at: str
    started_at: str | None = None
    status: str
    batch_id: str | None = None
    release_seq: int | None = None
    recovered: bool = False
    watermark: str | None = None
    accepted_count: int | None = None
    quarantined_count: int | None = None
    snapshot_at: str | None = None
    stages: list[PipelineStage] = []
    error: str | None = None


class PipelineRunList(BaseModel):
    total: int
    limit: int
    offset: int
    runs: list[PipelineRun]


class PublishBatch(BaseModel):
    batch_id: str
    event_type: str
    release_seq: int | None = None
    received_count: int
    accepted_count: int
    quarantined_count: int
    bronze_status: str | None = None
    published_at: datetime


class PublishBatchList(BaseModel):
    total: int
    received_total: int
    accepted_total: int
    quarantined_total: int
    limit: int
    offset: int
    batches: list[PublishBatch]


class ReplayNextBatch(BaseModel):
    release_seq: int
    batch_id: str
    event_type: str
    row_count: int
    watermark_after: str | None = None


class ReplayStatus(BaseModel):
    profile: str | None = None
    status: str
    last_release_seq: int
    last_batch_id: str | None = None
    watermark: str | None = None
    total_steps: int
    released_count: int
    updated_at: str | None = None
    next_batch: ReplayNextBatch | None = None


class QualityViolation(BaseModel):
    quarantine_id: int
    batch_id: str
    event_type: str
    reason_codes: list[str]
    order_item_id_raw: str | None = None
    order_id_raw: str | None = None
    quarantined_at: datetime


class QualityViolationList(BaseModel):
    total: int
    limit: int
    offset: int
    violations: list[QualityViolation]


class DeliveryRiskPrediction(BaseModel):
    order_id: int
    order_date: date
    market: str | None = None
    shipping_mode: str
    revenue: JsonDecimal
    risk_score: JsonDecimal
    baseline_scope: str
    baseline_outcome_count: int
    baseline_late_count: int
    above_threshold: bool


class DeliveryRiskResponse(BaseModel):
    snapshot_at: datetime
    model_version: str
    min_sample_size: int
    threshold_rule: str
    threshold_rate: JsonDecimal
    total: int
    above_threshold_total: int
    limit: int
    offset: int
    predictions: list[DeliveryRiskPrediction]


class BusinessAlert(BaseModel):
    alert_id: int
    detected_at: datetime
    metric: str
    scope: str
    baseline_rate: JsonDecimal
    observed_rate: JsonDecimal
    baseline_outcome_count: int
    observed_outcome_count: int
    baseline_late_count: int
    observed_late_count: int
    severity: str
    batch_id: str
    threshold_rule: str
    min_sample_size: int


class BusinessAlertList(BaseModel):
    snapshot_at: datetime
    total: int
    alerts: list[BusinessAlert]
