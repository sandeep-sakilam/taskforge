"""Token prices and the run cost tracker with a hard budget stop."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from taskforge.hashing import read_json, write_json
from taskforge.models.base import BudgetExceeded, Usage

# US dollars per million tokens: input, output, cache write, cache read.
PRICES: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
}
DEFAULT_PRICE = (5.00, 25.00, 6.25, 0.50)


def cost_of(model: str, usage: Usage) -> float:
    p_in, p_out, p_write, p_read = PRICES.get(model, DEFAULT_PRICE)
    total = (
        usage.input_tokens * p_in
        + usage.output_tokens * p_out
        + usage.cache_creation_input_tokens * p_write
        + usage.cache_read_input_tokens * p_read
    )
    return round(total / 1_000_000, 6)


class CostTracker:
    """Accumulates live spend; refuses a live call once the budget is reached.

    `entries` also records cached (replayed) responses with their original cost, so the
    report can show the cost of producing each task even when nothing was spent this time.
    """

    def __init__(
        self,
        budget_usd: float,
        ledger_path: Path | None = None,
        other_ledgers: list[Path] | None = None,
    ) -> None:
        self.budget_usd = budget_usd
        self.ledger_path = ledger_path
        self.entries: list[dict[str, Any]] = []
        # Live spend from before entries were kept across processes (older ledgers).
        self.untracked_live_usd = 0.0
        if ledger_path is not None and ledger_path.is_file():
            data = read_json(ledger_path)
            self.entries = list(data.get("entries", []))
            listed = sum(float(e["cost_usd"]) for e in self.entries if not e["cached"])
            self.untracked_live_usd = max(0.0, float(data.get("live_usd", 0.0)) - listed)
        # Spend recorded by other runs counts against the same budget.
        self.other_live_usd = 0.0
        for path in other_ledgers or []:
            if path.is_file() and path != ledger_path:
                self.other_live_usd += float(read_json(path).get("live_usd", 0.0))

    @property
    def live_usd(self) -> float:
        """Live spend of this ledger (this run)."""
        spent = sum(float(e["cost_usd"]) for e in self.entries if not e["cached"])
        return float(self.untracked_live_usd + spent)

    @property
    def total_live_usd(self) -> float:
        """Live spend of every run sharing the budget."""
        return self.live_usd + self.other_live_usd

    def check(self) -> None:
        if self.total_live_usd >= self.budget_usd:
            raise BudgetExceeded(
                f"model budget reached: spent ${self.total_live_usd:.2f} of "
                f"${self.budget_usd:.2f} (TASKFORGE_BUDGET_USD, all runs); "
                "stopping before the next model call"
            )

    def record(
        self, role: str, model: str, usage: Usage, cost: float, cached: bool, tags: dict[str, str]
    ) -> None:
        self.entries.append(
            {
                "role": role,
                "model": model,
                "input_tokens": usage.input_tokens,
                "output_tokens": usage.output_tokens,
                "cache_read_input_tokens": usage.cache_read_input_tokens,
                "cache_creation_input_tokens": usage.cache_creation_input_tokens,
                "cost_usd": cost,
                "cached": cached,
                **{f"tag_{k}": v for k, v in sorted(tags.items())},
            }
        )
        self.save()

    def summary(self) -> dict[str, Any]:
        by_role: dict[str, float] = {}
        tokens_in = tokens_out = 0
        for e in self.entries:
            by_role[e["role"]] = round(by_role.get(e["role"], 0.0) + e["cost_usd"], 6)
            tokens_in += e["input_tokens"] + e["cache_read_input_tokens"]
            tokens_in += e["cache_creation_input_tokens"]
            tokens_out += e["output_tokens"]
        return {
            "budget_usd": self.budget_usd,
            "live_usd": round(self.live_usd, 6),
            "recorded_usd": round(sum(e["cost_usd"] for e in self.entries), 6),
            "calls": len(self.entries),
            "cached_calls": sum(1 for e in self.entries if e["cached"]),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "by_role": dict(sorted(by_role.items())),
        }

    def save(self) -> None:
        if self.ledger_path is not None:
            write_json(self.ledger_path, {**self.summary(), "entries": self.entries})
