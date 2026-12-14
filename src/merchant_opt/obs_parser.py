"""Parser normalizing MerchantBench /observation packets (structured dict or rendered text)."""

from __future__ import annotations

import re
from typing import Any


def _find_float(pattern: str, text: str, default: float = 0.0) -> float:
    m = re.search(pattern, text)
    return float(m.group(1)) if m else default


def _find_int(pattern: str, text: str, default: int = 0) -> int:
    m = re.search(pattern, text)
    return int(m.group(1)) if m else default


def normalize_observation(obs: dict[str, Any]) -> dict[str, Any]:
    """Return a dict guaranteed to contain parsed tick, cash, supply, and shop sub-dicts."""
    if isinstance(obs.get("cash"), dict) and isinstance(obs.get("supply"), dict):
        return obs

    text = str(obs.get("text") or "")
    tk = obs.get("tick") or {}

    # Isolate the Cash: section so order status `insufficient_balance N` never collides with `balance`
    cash_section_match = re.search(r"Cash:\s*(.+?)(?:\n\n|\Z)", text, re.DOTALL)
    cash_text = cash_section_match.group(1) if cash_section_match else text

    active = _find_int(r"active\s+(\d+)\s*/\s*max\s+\d+", text, 0)
    max_slots = _find_int(r"active\s+\d+\s*/\s*max\s+(\d+)", text, 50)
    free_slots = _find_int(r"free\s+(\d+)", text, max(0, max_slots - active))

    cash = {
        "balance": _find_float(r"\bbalance\s+(-?[\d.]+)", cash_text, 0.0),
        "deposit_pool": _find_float(r"\bdeposit_pool\s+(-?[\d.]+)", cash_text, 1000.0),
        "in_transit": _find_float(r"\bin_transit\s+(-?[\d.]+)", cash_text, 0.0),
        "receivable": _find_float(r"\breceivable\s+(-?[\d.]+)", cash_text, 0.0),
        "net_assets": _find_float(r"\bnet_assets\s+(-?[\d.]+)", cash_text, 0.0),
        "cumulative_fine": _find_float(r"\bcumulative_fine\s+(-?[\d.]+)", cash_text, 0.0),
    }

    supply = {
        "listings": {
            "active": active,
            "max": max_slots,
            "free_slots": free_slots,
        },
        "events_since_last_observation": {
            "price_changes": _find_int(r"\bprice_changes\s+(\d+)", text, 0),
            "supplier_delists": _find_int(r"\bsupplier_delists\s+(\d+)", text, 0),
            "timeouts": _find_int(r"\btimeouts\s+(\d+)", text, 0),
            "stockouts": _find_int(r"\bstockouts\s+(\d+)", text, 0),
        },
        "current_risks": {
            "supplier_delisted": _find_int(r"\bsupplier_delisted\s+(\d+)", text, 0),
            "timeout_risk": _find_int(r"current risks:.*?timeout_risk\s+(\d+)", text, 0),
            "price_loss_risk": _find_int(r"\bprice_loss_risk\s+(\d+)", text, 0),
        },
        "new_risks_since_last_observation": {
            "supplier_delist": _find_int(r"new risks since last observation:.*?supplier_delist\s+(\d+)", text, 0),
            "price_change": _find_int(r"new risks since last observation:.*?price_change\s+(\d+)", text, 0),
            "timeout_risk": _find_int(r"new risks since last observation:.*?timeout_risk\s+(\d+)", text, 0),
        },
    }

    shop_score = _find_float(r"\bscore\s+([\d.]+)\s*/\s*stars", text, 4.0)
    shop_stars = _find_int(r"\bstars\s+(\d+)", text, 4)

    out = dict(obs)
    out["tick"] = tk
    out["cash"] = cash
    out["supply"] = supply
    out["shop"] = {"score": shop_score, "stars": shop_stars}
    return out
