"""Response models for the API."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PlainSerializer, field_validator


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


class ChartModeRow(BaseModel):
    shipping_mode: str
    orders: int
    units: int
    revenue: JsonDecimal
    profit: JsonDecimal
    outcome_count: int
    late_count: int
    late_shipping_rate: JsonDecimal | None = None
    avg_scheduled_days: JsonDecimal | None = None
    avg_real_days: JsonDecimal | None = None
    duration_count: int
    slower_count: int
    equal_count: int
    faster_count: int


class ChartMarketModeRow(BaseModel):
    market: str
    shipping_mode: str
    orders: int
    units: int
    revenue: JsonDecimal
    profit: JsonDecimal
    outcome_count: int
    late_count: int
    late_shipping_rate: JsonDecimal | None = None


class ChartMonthRow(BaseModel):
    month_start: date
    month_end: date
    orders: int
    units: int
    revenue: JsonDecimal
    profit: JsonDecimal
    outcome_count: int
    late_count: int
    late_shipping_rate: JsonDecimal | None = None


class ChartRegionRow(BaseModel):
    order_region: str
    orders: int
    units: int
    revenue: JsonDecimal
    profit: JsonDecimal
    outcome_count: int
    late_count: int
    late_shipping_rate: JsonDecimal | None = None


class ChartResponse(BaseModel):
    snapshot_at: datetime
    market: str | None = None
    shipping_mode: str | None = None
    order_region: str | None = None
    order_status: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    snapshot_late_rate: JsonDecimal | None = None
    totals: KpiTotals
    late_by_mode: list[ChartModeRow]
    duration_by_mode: list[ChartModeRow]
    market_mode: list[ChartMarketModeRow]
    monthly: list[ChartMonthRow]
    by_region: list[ChartRegionRow]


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


class ReplayControlResult(BaseModel):
    action: str
    status: str
    replay: ReplayStatus
    batch_id: str | None = None
    release_seq: int | None = None
    snapshot_at: str | None = None


class ReplayProgressStep(BaseModel):
    name: str
    label: str
    status: str


class ReplayProgress(BaseModel):
    action: str | None = None
    status: str
    batch_id: str | None = None
    release_seq: int | None = None
    current_step: str | None = None
    done_count: int = 0
    total_steps: int = 0
    steps: list[ReplayProgressStep] = Field(default_factory=list)
    error: str | None = None
    updated_at: str | None = None
    target_seq: int | None = None
    batches_completed: int = 0
    batches_total: int = 0


class ReplayUntilRequest(BaseModel):
    batch_number: int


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


class IncidentHypothesis(BaseModel):
    label: Literal["hypothesis"]
    statement: str


class IncidentEvidence(BaseModel):
    source: Literal["gold.business_alerts"]
    metric: str
    scope: str
    baseline_rate: JsonDecimal
    observed_rate: JsonDecimal
    baseline_outcome_count: int
    observed_outcome_count: int
    baseline_late_count: int
    observed_late_count: int
    batch_id: str
    threshold_rule: str
    min_sample_size: int


class IncidentReport(BaseModel):
    report_kind: Literal["template"]
    alert_id: int
    snapshot_at: datetime
    run_id: int
    detected_at: datetime
    severity: str
    title: str
    summary: str
    evidence: IncidentEvidence
    hypotheses: list[IncidentHypothesis]
    assumptions: list[str]


class RecommendationEvidence(BaseModel):
    source: Literal["gold.business_alerts"]
    metric: str
    scope: str
    baseline_rate: JsonDecimal
    observed_rate: JsonDecimal
    baseline_outcome_count: int
    observed_outcome_count: int
    baseline_late_count: int
    observed_late_count: int
    batch_id: str
    threshold_rule: str
    min_sample_size: int
    grain: Literal["shipping_outcome"]


class Recommendation(BaseModel):
    recommendation_id: int
    alert_id: int
    snapshot_at: datetime
    run_id: int
    scope: str
    metric: str
    title: str
    severity: str
    summary: str
    evidence: list[RecommendationEvidence]
    hypotheses: list[IncidentHypothesis]
    recommended_actions: list[str]
    assumptions: list[str]
    status: Literal["pending_review", "approved", "rejected", "assigned"]
    requires_human_approval: Literal[True]
    created_at: datetime


class RecommendationList(BaseModel):
    snapshot_at: datetime
    total: int
    recommendations: list[Recommendation]


def _stripped(value: str) -> str:
    text = value.strip()
    if not text:
        raise ValueError("must not be blank")
    return text


class DecisionCreate(BaseModel):
    action: Literal["approve", "reject"]
    reviewer: str = Field(min_length=1, max_length=200)
    rationale: str = Field(min_length=1, max_length=4000)

    @field_validator("reviewer", "rationale")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return _stripped(value)


class DecisionRecord(BaseModel):
    decision_id: int
    recommendation_id: int
    from_status: Literal["pending_review", "approved", "rejected", "assigned"]
    to_status: Literal["pending_review", "approved", "rejected", "assigned"]
    reviewer: str
    rationale: str
    evidence: list[RecommendationEvidence]
    decided_at: datetime


class DecisionResponse(BaseModel):
    recommendation: Recommendation
    decision: DecisionRecord


class TaskCreate(BaseModel):
    recommendation_id: int = Field(gt=0)
    owner: str = Field(min_length=1, max_length=200)
    due_date: date
    reviewer: str = Field(min_length=1, max_length=200)
    rationale: str = Field(min_length=1, max_length=4000)

    @field_validator("owner", "reviewer", "rationale")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return _stripped(value)


class ActionTask(BaseModel):
    task_id: int
    recommendation_id: int
    owner: str
    due_date: date
    reviewer: str
    rationale: str
    status: Literal["open"]
    created_at: datetime


class TaskResponse(BaseModel):
    recommendation: Recommendation
    task: ActionTask
    decision: DecisionRecord


class RecommendationDetail(BaseModel):
    recommendation: Recommendation
    decisions: list[DecisionRecord]
    task: ActionTask | None = None


class CopilotQuery(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    tool: Literal[
        "get_business_kpis",
        "analyze_shipping_mode",
        "get_high_risk_orders",
        "investigate_anomaly",
        "get_recommendations",
    ] | None = None

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        return _stripped(value)


class CopilotArguments(BaseModel):
    market: str | None = None
    shipping_mode: str | None = None
    limit: int | None = None


class CopilotClaim(BaseModel):
    tool: str
    metric: str
    scope: str
    grain: str
    source: str
    path: str
    value: JsonDecimal


class CopilotValidation(BaseModel):
    status: Literal["matched", "rejected"]
    checked_numbers: int
    mismatches: list[str]


class CopilotAnswer(BaseModel):
    schema_version: Literal["copilot_answer_v1"]
    model_version: Literal["template"]
    prompt_version: Literal["copilot_template_v1"]
    answer_status: Literal["answered", "evidence_only", "withheld", "unsupported"]
    snapshot_at: datetime | None
    tool: str | None
    arguments: CopilotArguments
    answer: str
    hypotheses: list[IncidentHypothesis]
    evidence: list[CopilotClaim]
    validation: CopilotValidation
    latency_ms: int
    score_model_version: str | None = None
