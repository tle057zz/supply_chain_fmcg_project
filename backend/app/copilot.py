"""Read-only copilot over the published KPI, risk, alert, and recommendation tools.

The question is never sent to SQL. A number stays in the answer only when it
matches the tool payload at the cited path. A mismatch is withheld and the
answer becomes an evidence-only report. This module does not approve, assign,
or change shipping, orders, or prices.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Callable

from backend.app.alerts import fetch_alerts
from backend.app.incidents import HYPOTHESES
from backend.app.kpis import fetch_kpis
from backend.app.orders import GoldNotPublished
from backend.app.recommendations import fetch_recommendations
from backend.app.risk import fetch_delivery_risk
from backend.app.schemas import _decimal_json

SCHEMA_VERSION = "copilot_answer_v1"
MODEL_VERSION = "template"
PROMPT_VERSION = "copilot_template_v1"
RISK_LIMIT = 5

SHIPPING_MODES = ("Same Day", "First Class", "Second Class", "Standard Class")
MARKETS = ("LATAM",)

SQL_PATTERN = re.compile(
    r"\b(select\b.+\bfrom\b|insert\s+into|delete\s+from|drop\s+table|"
    r"truncate\s+table|update\b.+\bset\b)\b",
    re.I,
)
PERIOD_PATTERN = re.compile(
    r"\b(last month|last week|last year|previous period|previous snapshot|"
    r"year over year|period over period|compared with last|compared to last|versus last)\b",
    re.I,
)
CAUSE_PATTERN = re.compile(r"\b(why|cause|caused|because)\b", re.I)
NUMBER_PATTERN = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?!\d)")

WITHHELD_ANSWER = (
    "The draft included a number that does not match the tool result. No figures are shown."
)

Loader = Callable[..., dict[str, Any]]


@dataclass(frozen=True)
class Claim:
    tool: str
    metric: str
    scope: str
    grain: str
    source: str
    path: str
    value: Decimal
    text: str


@dataclass
class Draft:
    tool: str
    parts: list[str]
    claims: list[Claim]

    def add(self, sentence: str) -> None:
        self.parts.append(sentence.strip())

    def cite(
        self,
        payload: dict[str, Any],
        path: str,
        *,
        metric: str,
        scope: str,
        grain: str,
        source: str,
    ) -> str:
        raw = lookup(payload, path)
        text = claim_text(raw)
        self.claims.append(
            Claim(
                tool=self.tool,
                metric=metric,
                scope=scope,
                grain=grain,
                source=source,
                path=path,
                value=as_decimal(raw),
                text=text,
            )
        )
        return text

    def answer(self) -> str:
        return " ".join(part for part in self.parts if part)


@dataclass(frozen=True)
class Choice:
    tool: str | None
    market: str | None
    shipping_mode: str | None
    reason: str | None
    asked_cause: bool


def claim_text(value: Any) -> str:
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError("Copilot claims cite integers and decimals.")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        return _decimal_json(value)
    raise TypeError("Copilot claims cite integers and decimals.")


def as_decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError("Copilot claims cite integers and decimals.")
    return Decimal(value)


def lookup(payload: Any, path: str) -> Any:
    current = payload
    for part in path.split("."):
        current = current[int(part)] if part.isdigit() else current[part]
    return current


def number_tokens(text: str) -> list[str]:
    return NUMBER_PATTERN.findall(text)


def _scope(market: str | None, shipping_mode: str | None) -> str:
    parts: list[str] = []
    if market:
        parts.append(f"market:{market}")
    if shipping_mode:
        parts.append(f"shipping_mode:{shipping_mode}")
    return "|".join(parts) if parts else "overall"


def _named(question: str, names: tuple[str, ...]) -> str | None:
    lowered = question.lower()
    for name in names:
        if name.lower() in lowered:
            return name
    return None


def select_tool(question: str, tool: str | None = None) -> Choice:
    """Pick one read-only tool. The question does not become a query argument."""
    market = _named(question, MARKETS)
    shipping_mode = _named(question, SHIPPING_MODES)
    asked_cause = CAUSE_PATTERN.search(question) is not None
    if SQL_PATTERN.search(question):
        return Choice(None, None, None, "The copilot does not run SQL from the question.", False)
    if PERIOD_PATTERN.search(question):
        return Choice(
            None,
            None,
            None,
            "Period comparison is not published. This copilot reads the current snapshot only.",
            False,
        )
    if re.search(r"\b(forecast|scenario|simulate|simulation|what if|savings)\b", question, re.I):
        return Choice(
            None,
            None,
            None,
            "Forecasts and scenario calculations are not part of this copilot.",
            False,
        )
    if tool:
        chosen = tool
    elif asked_cause or re.search(r"\b(alert|incident|anomal|spike)\b", question, re.I):
        chosen = "investigate_anomaly"
    elif re.search(r"\b(recommend|decision|approv|reject|assign)\b", question, re.I):
        chosen = "get_recommendations"
    elif re.search(r"\b(risk|open orders)\b", question, re.I):
        chosen = "get_high_risk_orders"
    elif shipping_mode or re.search(r"\b(shipping mode|by mode)\b", question, re.I):
        chosen = "analyze_shipping_mode"
    else:
        chosen = "get_business_kpis"
    if chosen in {"investigate_anomaly", "get_recommendations"}:
        market = None
        shipping_mode = None
    return Choice(chosen, market, shipping_mode, None, asked_cause)


def validate_narrative(answer: str, claims: list[Claim], payload: dict[str, Any]) -> list[str]:
    """Return a mismatch for every answer number that is not the cited tool value."""
    errors: list[str] = []
    if "$" in answer or "%" in answer:
        errors.append("Answer formats a number instead of copying the tool value.")
    tokens = number_tokens(answer)
    claim_texts = {claim.text for claim in claims}
    for token in tokens:
        if token not in claim_texts:
            errors.append(f"Answer number {token} is not in the tool result.")
    for claim in claims:
        if claim.text not in tokens:
            errors.append(f"Cited {claim.scope} {claim.metric} is missing from the answer.")
            continue
        try:
            actual = as_decimal(lookup(payload, claim.path))
        except (KeyError, IndexError, TypeError, ValueError):
            errors.append(f"Cited path {claim.path} is not in the tool result.")
            continue
        if actual != claim.value or claim_text(actual) != claim.text:
            errors.append(
                f"Cited {claim.scope} {claim.metric} does not match the tool result."
            )
    return errors


def _evidence_only(claims: list[Claim], payload: dict[str, Any]) -> tuple[str, list[Claim]]:
    rebuilt: list[Claim] = []
    parts: list[str] = []
    for claim in claims:
        actual = lookup(payload, claim.path)
        text = claim_text(actual)
        rebuilt.append(
            Claim(
                tool=claim.tool,
                metric=claim.metric,
                scope=claim.scope,
                grain=claim.grain,
                source=claim.source,
                path=claim.path,
                value=as_decimal(actual),
                text=text,
            )
        )
        parts.append(f"{claim.scope} {claim.metric} is {text}.")
    return " ".join(parts), rebuilt


def _response(
    *,
    answer_status: str,
    snapshot_at: Any,
    tool: str | None,
    market: str | None,
    shipping_mode: str | None,
    limit: int | None,
    answer: str,
    hypotheses: list[dict[str, str]],
    claims: list[Claim],
    validation_status: str,
    mismatches: list[str],
    started: float,
    score_model_version: str | None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "model_version": MODEL_VERSION,
        "prompt_version": PROMPT_VERSION,
        "answer_status": answer_status,
        "snapshot_at": snapshot_at,
        "tool": tool,
        "arguments": {
            "market": market,
            "shipping_mode": shipping_mode,
            "limit": limit,
        },
        "answer": answer,
        "hypotheses": hypotheses,
        "evidence": [
            {
                "tool": claim.tool,
                "metric": claim.metric,
                "scope": claim.scope,
                "grain": claim.grain,
                "source": claim.source,
                "path": claim.path,
                "value": claim.value,
            }
            for claim in claims
        ],
        "validation": {
            "status": validation_status,
            "checked_numbers": len(claims) if validation_status == "matched" else 0,
            "mismatches": mismatches,
        },
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "score_model_version": score_model_version,
    }


def finish_draft(
    draft: Draft,
    payload: dict[str, Any],
    *,
    market: str | None,
    shipping_mode: str | None,
    limit: int | None,
    hypotheses: list[dict[str, str]],
    started: float,
    score_model_version: str | None = None,
) -> dict[str, Any]:
    """Keep the draft when every number matches. Otherwise withhold it."""
    answer = draft.answer()
    mismatches = validate_narrative(answer, draft.claims, payload)
    if not mismatches:
        return _response(
            answer_status="answered",
            snapshot_at=payload.get("snapshot_at"),
            tool=draft.tool,
            market=market,
            shipping_mode=shipping_mode,
            limit=limit,
            answer=answer,
            hypotheses=hypotheses,
            claims=draft.claims,
            validation_status="matched",
            mismatches=[],
            started=started,
            score_model_version=score_model_version,
        )
    try:
        fallback, fallback_claims = _evidence_only(draft.claims, payload)
        fallback_errors = validate_narrative(fallback, fallback_claims, payload)
    except (KeyError, IndexError, TypeError, ValueError):
        fallback_errors = ["Evidence-only report could not be checked."]
        fallback = ""
        fallback_claims = []
    if fallback_errors:
        return _response(
            answer_status="withheld",
            snapshot_at=payload.get("snapshot_at"),
            tool=draft.tool,
            market=market,
            shipping_mode=shipping_mode,
            limit=limit,
            answer=WITHHELD_ANSWER,
            hypotheses=[],
            claims=[],
            validation_status="rejected",
            mismatches=[*mismatches, *fallback_errors],
            started=started,
            score_model_version=None,
        )
    return _response(
        answer_status="evidence_only",
        snapshot_at=payload.get("snapshot_at"),
        tool=draft.tool,
        market=market,
        shipping_mode=shipping_mode,
        limit=limit,
        answer=fallback,
        hypotheses=hypotheses,
        claims=fallback_claims,
        validation_status="matched",
        mismatches=mismatches,
        started=started,
        score_model_version=score_model_version,
    )


def _hypothesis_sentence(items: tuple[dict[str, str], ...] | list[dict[str, str]]) -> str:
    statements = " ".join(f"Hypothesis: {item['statement']}." for item in items)
    return f"{statements} These are not findings."


def _decision_note(question: str) -> str | None:
    if re.search(r"\b(approve|reject|assign)\b", question, re.I):
        return (
            "Approval, rejection, and assignment stay on the decision forms. "
            "This answer does not change a recommendation."
        )
    return None


def render_kpis(draft: Draft, payload: dict[str, Any], choice: Choice, question: str) -> None:
    if choice.asked_cause:
        draft.add("The stored records do not establish a cause.")
    note = _decision_note(question)
    if note:
        draft.add(note)
    scope = _scope(choice.market, choice.shipping_mode)
    source = "gold.current_snapshot" if scope == "overall" else "gold.kpi_by_market_mode"
    totals = payload["totals"]
    orders = draft.cite(payload, "totals.orders", metric="orders", scope=scope, grain="order", source=source)
    units = draft.cite(payload, "totals.units", metric="units", scope=scope, grain="order", source=source)
    revenue = draft.cite(
        payload, "totals.revenue", metric="revenue", scope=scope, grain="order_item", source=source
    )
    profit = draft.cite(
        payload, "totals.profit", metric="profit", scope=scope, grain="order_item", source=source
    )
    late = draft.cite(
        payload,
        "totals.late_count",
        metric="late_count",
        scope=scope,
        grain="shipping_outcome",
        source=source,
    )
    outcomes = draft.cite(
        payload,
        "totals.outcome_count",
        metric="outcome_count",
        scope=scope,
        grain="shipping_outcome",
        source=source,
    )
    if totals["late_shipping_rate"] is None:
        draft.add(
            f"Published orders are {orders}. Units are {units}. Revenue is {revenue}. "
            f"Profit is {profit}. Late outcomes are {late} out of {outcomes}. "
            "No late shipping rate is published for this scope."
        )
        return
    rate = draft.cite(
        payload,
        "totals.late_shipping_rate",
        metric="late_shipping_rate",
        scope=scope,
        grain="shipping_outcome",
        source=source,
    )
    draft.add(
        f"Published orders are {orders}. Units are {units}. Revenue is {revenue}. "
        f"Profit is {profit}. Late shipping rate is {rate}, "
        f"from {late} late outcomes out of {outcomes}."
    )


def render_modes(draft: Draft, payload: dict[str, Any], choice: Choice, question: str) -> None:
    if choice.asked_cause:
        draft.add("The stored records do not establish a cause.")
    note = _decision_note(question)
    if note:
        draft.add(note)
    if choice.shipping_mode or choice.market:
        render_kpis(
            draft,
            payload,
            Choice(choice.tool, choice.market, choice.shipping_mode, None, False),
            "",
        )
        return
    slices = payload["slices"]
    if not slices:
        draft.add("No shipping-mode slices are published for the current snapshot.")
        return
    sentences: list[str] = []
    for index, row in enumerate(slices):
        scope = _scope(row["market"], row["shipping_mode"])
        label = f"{row['market']} {row['shipping_mode']}"
        if row["late_shipping_rate"] is None:
            sentences.append(f"{label} has no published late shipping rate.")
            continue
        rate = draft.cite(
            payload,
            f"slices.{index}.late_shipping_rate",
            metric="late_shipping_rate",
            scope=scope,
            grain="shipping_outcome",
            source="gold.kpi_by_market_mode",
        )
        late = draft.cite(
            payload,
            f"slices.{index}.late_count",
            metric="late_count",
            scope=scope,
            grain="shipping_outcome",
            source="gold.kpi_by_market_mode",
        )
        outcomes = draft.cite(
            payload,
            f"slices.{index}.outcome_count",
            metric="outcome_count",
            scope=scope,
            grain="shipping_outcome",
            source="gold.kpi_by_market_mode",
        )
        sentences.append(
            f"{label} late shipping rate is {rate}, from {late} late outcomes out of {outcomes}."
        )
    draft.add(" ".join(sentences))


def render_risk(draft: Draft, payload: dict[str, Any], choice: Choice, question: str) -> None:
    if choice.asked_cause:
        draft.add("The stored records do not establish a cause.")
    note = _decision_note(question)
    if note:
        draft.add(note)
    scope = _scope(choice.market, choice.shipping_mode)
    total = draft.cite(
        payload,
        "total",
        metric="scored_orders",
        scope=scope,
        grain="order",
        source="gold.feature_delivery_risk",
    )
    above = draft.cite(
        payload,
        "above_threshold_total",
        metric="above_threshold_orders",
        scope=scope,
        grain="order",
        source="gold.feature_delivery_risk",
    )
    threshold = draft.cite(
        payload,
        "threshold_rate",
        metric="threshold_rate",
        scope="overall",
        grain="shipping_outcome",
        source="gold.delivery_risk_publish",
    )
    predictions = payload["predictions"]
    if not predictions:
        draft.add(
            f"{total} open orders are scored. {above} are above the snapshot late rate {threshold}."
        )
        return
    order_id = draft.cite(
        payload,
        "predictions.0.order_id",
        metric="order_id",
        scope=predictions[0]["baseline_scope"],
        grain="order",
        source="gold.feature_delivery_risk",
    )
    score = draft.cite(
        payload,
        "predictions.0.risk_score",
        metric="risk_score",
        scope=predictions[0]["baseline_scope"],
        grain="shipping_outcome",
        source="gold.feature_delivery_risk",
    )
    draft.add(
        f"{total} open orders are scored. {above} are above the snapshot late rate {threshold}. "
        f"The highest returned score is {score} on order {order_id}."
    )


def render_alerts(draft: Draft, payload: dict[str, Any], choice: Choice, question: str) -> list[dict[str, str]]:
    if choice.asked_cause:
        draft.add("The stored records do not establish a cause.")
    note = _decision_note(question)
    if note:
        draft.add(note)
    alerts = payload["alerts"]
    if not alerts:
        draft.add("No late-shipping alerts are stored for the current snapshot.")
        return []
    draft.add(_hypothesis_sentence(HYPOTHESES))
    sentences: list[str] = []
    for index, alert in enumerate(alerts):
        scope = alert["scope"]
        alert_id = draft.cite(
            payload,
            f"alerts.{index}.alert_id",
            metric="alert_id",
            scope=scope,
            grain="shipping_outcome",
            source="gold.business_alerts",
        )
        observed = draft.cite(
            payload,
            f"alerts.{index}.observed_rate",
            metric="observed_rate",
            scope=scope,
            grain="shipping_outcome",
            source="gold.business_alerts",
        )
        baseline = draft.cite(
            payload,
            f"alerts.{index}.baseline_rate",
            metric="baseline_rate",
            scope=scope,
            grain="shipping_outcome",
            source="gold.business_alerts",
        )
        observed_late = draft.cite(
            payload,
            f"alerts.{index}.observed_late_count",
            metric="observed_late_count",
            scope=scope,
            grain="shipping_outcome",
            source="gold.business_alerts",
        )
        observed_count = draft.cite(
            payload,
            f"alerts.{index}.observed_outcome_count",
            metric="observed_outcome_count",
            scope=scope,
            grain="shipping_outcome",
            source="gold.business_alerts",
        )
        baseline_late = draft.cite(
            payload,
            f"alerts.{index}.baseline_late_count",
            metric="baseline_late_count",
            scope=scope,
            grain="shipping_outcome",
            source="gold.business_alerts",
        )
        baseline_count = draft.cite(
            payload,
            f"alerts.{index}.baseline_outcome_count",
            metric="baseline_outcome_count",
            scope=scope,
            grain="shipping_outcome",
            source="gold.business_alerts",
        )
        sentences.append(
            f"Alert {alert_id} for {scope} has observed rate {observed} "
            f"and baseline rate {baseline}. "
            f"Observed outcomes are {observed_late} late out of {observed_count}. "
            f"Baseline outcomes are {baseline_late} late out of {baseline_count}."
        )
    draft.add(" ".join(sentences))
    return [dict(item) for item in HYPOTHESES]


def render_recommendations(
    draft: Draft, payload: dict[str, Any], choice: Choice, question: str
) -> list[dict[str, str]]:
    if choice.asked_cause:
        draft.add("The stored records do not establish a cause.")
    note = _decision_note(question)
    if note:
        draft.add(note)
    rows = payload["recommendations"]
    if not rows:
        draft.add("No recommendations are stored for the current snapshot.")
        return []
    hypotheses: list[dict[str, str]] = []
    seen: set[str] = set()
    for index, row in enumerate(rows):
        for item in row["hypotheses"]:
            if item["label"] == "hypothesis" and item["statement"] not in seen:
                seen.add(item["statement"])
                hypotheses.append({"label": "hypothesis", "statement": item["statement"]})
    if hypotheses:
        draft.add(_hypothesis_sentence(hypotheses))
    sentences: list[str] = []
    for index, row in enumerate(rows):
        scope = row["scope"]
        recommendation_id = draft.cite(
            payload,
            f"recommendations.{index}.recommendation_id",
            metric="recommendation_id",
            scope=scope,
            grain="recommendation",
            source="gold.ai_recommendations",
        )
        evidence = row["evidence"]
        if not evidence:
            sentences.append(f"Recommendation {recommendation_id} for {scope} is {row['status']}.")
            continue
        observed = draft.cite(
            payload,
            f"recommendations.{index}.evidence.0.observed_rate",
            metric="observed_rate",
            scope=scope,
            grain="shipping_outcome",
            source="gold.ai_recommendations",
        )
        baseline = draft.cite(
            payload,
            f"recommendations.{index}.evidence.0.baseline_rate",
            metric="baseline_rate",
            scope=scope,
            grain="shipping_outcome",
            source="gold.ai_recommendations",
        )
        sentences.append(
            f"Recommendation {recommendation_id} for {scope} is {row['status']}. "
            f"Observed late shipping rate is {observed}. "
            f"Baseline late shipping rate is {baseline}."
        )
    draft.add(" ".join(sentences))
    return hypotheses


def compose(
    choice: Choice,
    payload: dict[str, Any],
    question: str,
    *,
    started: float | None = None,
) -> dict[str, Any]:
    """Build and validate an answer from one tool payload. Does not read the warehouse."""
    started = time.perf_counter() if started is None else started
    draft = Draft(tool=choice.tool or "", parts=[], claims=[])
    hypotheses: list[dict[str, str]] = []
    limit = RISK_LIMIT if choice.tool == "get_high_risk_orders" else None
    score_model = None
    if choice.tool == "get_business_kpis":
        render_kpis(draft, payload, choice, question)
    elif choice.tool == "analyze_shipping_mode":
        render_modes(draft, payload, choice, question)
    elif choice.tool == "get_high_risk_orders":
        score_model = payload.get("model_version")
        render_risk(draft, payload, choice, question)
    elif choice.tool == "investigate_anomaly":
        hypotheses = render_alerts(draft, payload, choice, question)
    elif choice.tool == "get_recommendations":
        hypotheses = render_recommendations(draft, payload, choice, question)
    else:
        raise ValueError(f"Unknown copilot tool: {choice.tool}")
    return finish_draft(
        draft,
        payload,
        market=choice.market,
        shipping_mode=choice.shipping_mode,
        limit=limit,
        hypotheses=hypotheses,
        started=started,
        score_model_version=score_model if isinstance(score_model, str) else None,
    )


def _load_kpis(market: str | None, shipping_mode: str | None) -> dict[str, Any]:
    payload = fetch_kpis(market=market, shipping_mode=shipping_mode)
    if payload is None:
        raise GoldNotPublished()
    return payload


def _load_risk(market: str | None, shipping_mode: str | None) -> dict[str, Any]:
    return fetch_delivery_risk(
        market=market,
        shipping_mode=shipping_mode,
        limit=RISK_LIMIT,
        offset=0,
    )


DEFAULT_LOADERS: dict[str, Loader] = {
    "get_business_kpis": _load_kpis,
    "analyze_shipping_mode": _load_kpis,
    "get_high_risk_orders": _load_risk,
    "investigate_anomaly": lambda market, shipping_mode: fetch_alerts(),
    "get_recommendations": lambda market, shipping_mode: fetch_recommendations(),
}


def answer_question(
    question: str,
    tool: str | None = None,
    *,
    loaders: dict[str, Loader] | None = None,
) -> dict[str, Any]:
    """Answer one question from a single read-only tool."""
    started = time.perf_counter()
    text = question.strip()
    choice = select_tool(text, tool)
    if choice.reason:
        if number_tokens(choice.reason):
            raise RuntimeError("Unsupported copilot reply contains a number.")
        return _response(
            answer_status="unsupported",
            snapshot_at=None,
            tool=None,
            market=None,
            shipping_mode=None,
            limit=None,
            answer=choice.reason,
            hypotheses=[],
            claims=[],
            validation_status="matched",
            mismatches=[],
            started=started,
            score_model_version=None,
        )
    loader = (loaders or DEFAULT_LOADERS)[choice.tool or ""]
    payload = loader(market=choice.market, shipping_mode=choice.shipping_mode)
    return compose(choice, payload, text, started=started)
