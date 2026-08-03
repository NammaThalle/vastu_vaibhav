"""The payment schedule printed on a quote: what share of the total is asked for when.

Amounts are worked out from the quote total, never stored, so editing a quote moves them. The
first stages are rounded to whole rupees and the last one takes the rest, so they always add up.
The business settings can replace the stages with quote.paymentSchedule, a list of
{"label": ..., "percent": ...} that adds up to 100.
"""
from dataclasses import dataclass

from app.core.config import settings

DEFAULT_STAGES = [
    ("Advance to confirm the order", 50),
    ("Before installation", 20),
    ("After installation", 30),
]


@dataclass(frozen=True)
class Stage:
    label: str
    percent: int
    amount: int


def stage_definitions() -> list[tuple[str, int]]:
    configured = settings.APP_CONFIG.get("quote", {}).get("paymentSchedule")
    try:
        stages = [(str(s["label"]), int(s["percent"])) for s in configured or []]
    except (KeyError, TypeError, ValueError):
        return DEFAULT_STAGES
    return stages if stages and sum(percent for _, percent in stages) == 100 else DEFAULT_STAGES


def schedule(total: int) -> list[Stage]:
    stages, asked = [], 0
    definitions = stage_definitions()
    for index, (label, percent) in enumerate(definitions):
        amount = total - asked if index == len(definitions) - 1 else round(total * percent / 100)
        stages.append(Stage(label, percent, amount))
        asked += amount
    return stages


def due_stages(status: str, count: int) -> int:
    """How many stages should have been paid by now: the advance while the quote waits or is approved,
    then up to the one before installation once work has started, and everything once it is all installed."""
    return {"open": 1, "approved": 1, "part_billed": 2, "accepted": count}.get(status, 0)
