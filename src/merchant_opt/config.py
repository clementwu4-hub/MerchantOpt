"""Configuration and ablation toggles for the MerchantOpt v0.5 commercial agent harness."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class HarnessConfig:
    """Every optimization middleware can be toggled independently for rigorous ablation studies."""

    # Middleware toggles (all True = Full MerchantOpt v0.5 Harness)
    enable_ledger: bool = True
    enable_guardrail: bool = True
    enable_sidecar_tools: bool = True
    enable_event_triage: bool = True
    enable_watchdog: bool = True
    enable_auto_hydration: bool = True
    # Disabled by default after ablation proved LLM strategic judgment outperforms forced delisting
    # on transient timeout_risk (¥521,958 vs ¥198,055 on official MerchantBench 30d seed=42).
    enable_auto_hygiene: bool = False

    # Execution & context budget (prefix-cache friendly semantic compaction)
    max_hops_per_step: int = 8
    compact_trigger_tokens: int = 45000
    compact_keep_tokens: int = 8000
    periodic_review_days: int = 3
    target_min_utilization: float = 0.85

    # CFO Guardrail parameters (general commercial sanity rules, zero benchmark leakage)
    min_markup_ratio: float = 1.15
    max_markup_ratio: float = 20.0
    deposit_drop_alert_delta: float = 35.0

    # Model settings (180s timeout accommodates long thinking turns on reasoning models)
    model: str = "deepseek-chat"
    temperature: float = 0.2
    timeout: float = 180.0

    def tag(self) -> str:
        flags = []
        if self.enable_ledger:
            flags.append("ledger")
        if self.enable_guardrail:
            flags.append("cfo")
        if self.enable_sidecar_tools:
            flags.append("sidecar")
        if self.enable_event_triage:
            flags.append("triage")
        if self.enable_watchdog:
            flags.append("watchdog")
        if self.enable_auto_hydration:
            flags.append("hydrate")
        if self.enable_auto_hygiene:
            flags.append("hygiene")
        return "+".join(flags) if flags else "bare"
