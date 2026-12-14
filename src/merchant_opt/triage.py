"""Middleware 4: Adaptive Event-Driven Triage v0.4.

Fixes the periodic-review starvation bug in v0.3:
  - Tracks `last_periodic_review_day` independently from `URGENT_RISK` wakeups, so frequent
    single-item supply alerts never starve full-portfolio pruning, repricing, and shelf scaling.
  - Triggers proactive cash-squeeze throttling earlier (`balance < 450`) to prevent `balance == 0`
    and eliminate high-weight `insufficient_balance` penalties that drag down shop rating.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from merchant_opt.config import HarnessConfig
from merchant_opt.ledger import CommercialLedger


@dataclass(frozen=True)
class TriageDecision:
    invoke_llm: bool
    mode: str  # "SKIP" | "BOOTSTRAP" | "URGENT_RISK" | "PERIODIC_REVIEW" | "ALWAYS_ON"
    reasons: list[str]


class EventTriageController:
    def __init__(self, config: HarnessConfig) -> None:
        self.config = config
        self.last_periodic_review_day: int = 1
        self.last_alerted_deposit: float | None = None
        self.last_cash_squeeze_step: int = -999

    def decide(self, obs: dict[str, Any], ledger: CommercialLedger) -> TriageDecision:
        if not self.config.enable_event_triage:
            return TriageDecision(True, "ALWAYS_ON", ["event triage disabled"])

        tk = obs.get("tick") or {}
        day = int(tk.get("day", ledger.current_day))
        step = int(tk.get("step", ledger.current_step))
        supply = obs.get("supply") or {}
        listings = supply.get("listings") or {}
        active = int(listings.get("active", 0))
        max_slots = max(1, int(listings.get("max", 50)))
        cur_risks = supply.get("current_risks") or {}
        new_risks = supply.get("new_risks_since_last_observation") or {}
        cash = obs.get("cash") or {}
        balance = float(cash.get("balance", 0.0))
        deposit = float(cash.get("deposit_pool", 1000.0))

        reasons: list[str] = []

        # 1. Cold start or critically empty shelf
        if active == 0 or (day <= 2 and active < int(max_slots * self.config.target_min_utilization)):
            reasons.append(f"bootstrap shelf utilization ({active}/{max_slots})")
            self.last_alerted_deposit = deposit
            return TriageDecision(True, "BOOTSTRAP", reasons)

        # 2. Scheduled periodic strategic review (NEVER starved by URGENT_RISK!)
        periodic_due = (day - self.last_periodic_review_day) >= self.config.periodic_review_days

        # 3. Actionable supply-chain emergencies
        if int(cur_risks.get("supplier_delisted", 0)) > 0:
            reasons.append(f"supplier_delisted={cur_risks['supplier_delisted']}")
        if int(cur_risks.get("price_loss_risk", 0)) > 0:
            reasons.append(f"price_loss_risk={cur_risks['price_loss_risk']}")
        if int(new_risks.get("supplier_delist", 0)) > 0:
            reasons.append(f"new_supplier_delist={new_risks['supplier_delist']}")
        if int(new_risks.get("price_change", 0)) > 0:
            reasons.append(f"new_price_change={new_risks['price_change']}")

        if self.last_alerted_deposit is not None and (self.last_alerted_deposit - deposit) >= self.config.deposit_drop_alert_delta:
            reasons.append(f"deposit dropped ({self.last_alerted_deposit:.1f} -> {deposit:.1f})")

        # Proactive working-capital throttle BEFORE balance hits 0 (prevents 1.0-star weight-3 penalties!)
        if balance < 450.0 and active > 0 and (step - self.last_cash_squeeze_step) >= 24:
            self.last_cash_squeeze_step = step
            reasons.append(f"proactive cash throttle (balance={balance:.1f})")

        if periodic_due:
            self.last_periodic_review_day = day
            self.last_alerted_deposit = deposit
            full_reasons = [f"scheduled {self.config.periodic_review_days}-day review"]
            if active < int(max_slots * self.config.target_min_utilization):
                full_reasons.append(f"scale shelf ({active}/{max_slots})")
            full_reasons.extend(reasons)
            return TriageDecision(True, "PERIODIC_REVIEW", full_reasons)

        if reasons:
            self.last_alerted_deposit = deposit
            return TriageDecision(True, "URGENT_RISK", reasons)

        if self.last_alerted_deposit is None:
            self.last_alerted_deposit = deposit
        return TriageDecision(False, "SKIP", ["routine calm tick; deferring to periodic review"])
