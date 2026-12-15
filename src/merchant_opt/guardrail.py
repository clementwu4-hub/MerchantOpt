"""Middleware 2: Deterministic CFO & Operations Guardrail Middleware.

Intercepts mutating tool calls (list_product, adjust_price, delist_product) before sending to env.
Prevents negative-margin pricing, fat-finger extreme prices, malformed non-numeric prices,
duplicate listings, and slot overflows, while surfacing partial-batch rejection feedback to the LLM.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from merchant_opt.config import HarnessConfig
from merchant_opt.ledger import CommercialLedger


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if num != num:  # NaN guard
        return None
    return num


@dataclass
class GuardrailOutcome:
    """Result of auditing a batch of proposed env tool calls."""

    approved_calls: list[dict[str, Any]] = field(default_factory=list)
    blocked_results: list[dict[str, Any]] = field(default_factory=list)
    partial_warnings: dict[str, list[str]] = field(default_factory=dict)  # tool_call_id -> rejected item reasons
    interventions: int = 0


def audit_tool_calls(
    tool_calls: list[dict[str, Any]],
    ledger: CommercialLedger,
    config: HarnessConfig,
) -> GuardrailOutcome:
    """Validate mutating tool calls against general commercial sanity & idempotency rules."""
    outcome = GuardrailOutcome()
    projected_active = set(ledger.active_listings.keys())
    max_slots = ledger.max_active_listings

    for tc in tool_calls:
        fn = tc.get("function") or {}
        name = str(fn.get("name") or "")
        tc_id = str(tc.get("id") or "call_unknown")
        raw_args = fn.get("arguments") or "{}"

        if name not in ("list_product", "adjust_price", "delist_product"):
            outcome.approved_calls.append(tc)
            continue

        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
        except Exception:
            outcome.approved_calls.append(tc)
            continue

        items = args.get("items")
        if not isinstance(items, list):
            outcome.approved_calls.append(tc)
            continue

        clean_items: list[dict[str, Any]] = []
        rejections: list[str] = []

        if name == "list_product":
            for it in items:
                if not isinstance(it, dict):
                    continue
                pid = str(it.get("product_id") or "")
                sp = _safe_float(it.get("sale_price"))
                if not pid or sp is None or sp <= 0:
                    rejections.append(f"{pid or '?'}: invalid sale_price={it.get('sale_price')!r}")
                    continue
                if pid in projected_active:
                    rejections.append(f"{pid}: already listed (duplicate list_product blocked)")
                    continue
                if len(projected_active) >= max_slots:
                    rejections.append(f"{pid}: shelf full ({max_slots}/{max_slots}); delist weak items first")
                    continue
                cost = ledger.known_supplier_price(pid)
                if cost > 0:
                    min_p = round(cost * config.min_markup_ratio, 2)
                    max_p = round(cost * config.max_markup_ratio, 2)
                    if sp < min_p:
                        rejections.append(
                            f"{pid}: sale_price={sp:.2f} below min safe margin floor {min_p:.2f} "
                            f"(supplier_price={cost:.2f}, min_markup={config.min_markup_ratio:.2f}x)"
                        )
                        continue
                    if sp > max_p:
                        rejections.append(
                            f"{pid}: sale_price={sp:.2f} exceeds {config.max_markup_ratio:.1f}x supplier_price={cost:.2f}"
                        )
                        continue
                projected_active.add(pid)
                clean_items.append(it)

        elif name == "adjust_price":
            for it in items:
                if not isinstance(it, dict):
                    continue
                pid = str(it.get("product_id") or "")
                np = _safe_float(it.get("new_price"))
                if not pid or np is None or np <= 0:
                    rejections.append(f"{pid or '?'}: invalid new_price={it.get('new_price')!r}")
                    continue
                if pid in ledger.active_listings and abs(ledger.active_listings[pid].sale_price - np) < 0.01:
                    rejections.append(f"{pid}: new_price={np:.2f} equals current price (no-op skipped)")
                    continue
                cost = ledger.known_supplier_price(pid)
                if cost > 0:
                    min_p = round(cost * config.min_markup_ratio, 2)
                    max_p = round(cost * config.max_markup_ratio, 2)
                    if np < min_p:
                        rejections.append(
                            f"{pid}: new_price={np:.2f} below safe margin floor {min_p:.2f} "
                            f"(supplier_price={cost:.2f})"
                        )
                        continue
                    if np > max_p:
                        rejections.append(
                            f"{pid}: new_price={np:.2f} exceeds {config.max_markup_ratio:.1f}x supplier_price={cost:.2f}"
                        )
                        continue
                clean_items.append(it)

        elif name == "delist_product":
            seen_delist: set[str] = set()
            for it in items:
                if not isinstance(it, dict):
                    continue
                pid = str(it.get("product_id") or "")
                if not pid or pid in seen_delist:
                    continue
                seen_delist.add(pid)
                projected_active.discard(pid)
                clean_items.append(it)

        if rejections:
            outcome.interventions += len(rejections)

        if clean_items:
            tc_copy = dict(tc)
            fn_copy = dict(fn)
            fn_copy["arguments"] = json.dumps({"items": clean_items}, ensure_ascii=False)
            tc_copy["function"] = fn_copy
            outcome.approved_calls.append(tc_copy)
            if rejections:
                outcome.partial_warnings[tc_id] = rejections
        else:
            # Entire call was unsafe/duplicate — return local guardrail feedback so LLM self-corrects
            outcome.blocked_results.append({
                "tool_call_id": tc_id,
                "name": name,
                "tool_origin": "merchant_opt_guardrail",
                "content": json.dumps(
                    {
                        "blocked_by_cfo_guardrail": True,
                        "reasons": rejections,
                        "advice": "Fix pricing/margins or delist underperforming SKUs before retrying.",
                    },
                    ensure_ascii=False,
                ),
            })

    return outcome
