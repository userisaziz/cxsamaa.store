"""Speaker matching outcomes: EMP_ID, CUSTOMER or REVIEW (diagram).

REVIEW is written to the review queue and the pipeline keeps going. Nothing
here blocks a run.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

EMP_ID = "EMP_ID"
CUSTOMER = "CUSTOMER"
REVIEW = "REVIEW"
DEFAULT_THRESHOLD = 0.6
DEFAULT_MARGIN = 0.05  # best match must beat the runner-up by this much
CUSTOMER_BAND = 0.15  # scores this far below threshold are clearly a customer


@dataclass(frozen=True)
class MatchOutcome:
    kind: str
    salesperson_id: str | None
    score: float | None
    runner_up: float | None
    reason: str = ""
    extra: dict = field(default_factory=dict)


def threshold_for(
    store_thresholds: dict[str, float] | None, mic_id: str | None
) -> float:
    if store_thresholds and mic_id and mic_id in store_thresholds:
        return float(store_thresholds[mic_id])
    return DEFAULT_THRESHOLD


def decide_outcome(
    scores: dict[str, float],
    threshold: float = DEFAULT_THRESHOLD,
    margin: float = DEFAULT_MARGIN,
) -> MatchOutcome:
    """Map per-salesperson similarity scores to one outcome."""
    if not scores:
        return MatchOutcome(CUSTOMER, None, None, None, "no enrolled voiceprints")
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best_id, best = ranked[0]
    runner = ranked[1][1] if len(ranked) > 1 else None
    if best >= threshold and (runner is None or best - runner >= margin):
        return MatchOutcome(
            EMP_ID, best_id, best, runner, "clear match above threshold"
        )
    if best < threshold - CUSTOMER_BAND:
        return MatchOutcome(CUSTOMER, None, best, runner, "well below threshold")
    return MatchOutcome(
        REVIEW, None, best, runner, "ambiguous score or close runner-up"
    )


def route_outcome(outcome: MatchOutcome, recording_id: str | None) -> MatchOutcome:
    """Send REVIEW to the review queue. Never raises, so the pipeline keeps going."""
    if outcome.kind != REVIEW:
        return outcome
    try:
        from src.services.review_queue import open_review_item_sync

        open_review_item_sync(
            kind="voiceprint_match",
            payload={
                "score": outcome.score,
                "runner_up": outcome.runner_up,
                "reason": outcome.reason,
            },
            recording_id=recording_id,
        )
    except Exception as exc:  # noqa: BLE001 - the queue must never stop a run
        logger.error("Could not queue REVIEW for %s: %s", recording_id, exc)
    return outcome
