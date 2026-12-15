"""Middleware 3: Deterministic Agent-Side Financial & Portfolio Sidecar Tools v0.3.

Uses MerchantBench's officially supported non-env `tool_origin="merchant_opt_sidecar"` convention.
Focuses on working-capital ROI, profit per order, margin health, and pricing elasticity scenarios.
"""

from __future__ import annotations

import json
from typing import Any

from merchant_opt.ledger import CommercialLedger

SIDECAR_TOOL_ORIGIN = "merchant_opt_sidecar"

SIDECAR_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "analyze_portfolio_health",
            "description": (
                "[Local Sidecar Tool] Deterministically analyze all cached active listings: "
                "computes exact markup ratio, working-capital ROI (unit_profit / supplier_price), "
                "flags low-margin or high-fine bleeders, flags stale zero-sale zombies, and ranks top winners."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "min_markup": {
                        "type": "number",
                        "default": 1.60,
                        "description": "Minimum target sale_price / supplier_price ratio.",
                    },
                    "stale_days_threshold": {
                        "type": "number",
                        "default": 8.0,
                        "description": "Flag listings with days_without_sales >= threshold.",
                    },
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compute_pricing_scenarios",
            "description": (
                "[Local Sidecar Tool] Compute exact unit gross profit, margin %, and working-capital ROI "
                "for a given supplier_price across neutral retail markups (1.5x to 6.0x)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "supplier_price": {"type": "number", "description": "Current supplier cost per unit."},
                },
                "required": ["supplier_price"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_memory_ledger",
            "description": (
                "[Local Sidecar Tool] Query long-term agent memory: supplier incident history, "
                "previously delisted toxic SKUs, and recent supply-chain anomalies."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        },
    },
]

SIDECAR_TOOL_NAMES = {s["function"]["name"] for s in SIDECAR_TOOL_SCHEMAS}


def execute_sidecar_tool(
    name: str,
    args: dict[str, Any],
    ledger: CommercialLedger,
) -> str:
    """Execute a deterministic agent-side analytical tool and return compact JSON."""
    if name == "analyze_portfolio_health":
        min_markup = float(args.get("min_markup", 1.60))
        stale_days = float(args.get("stale_days_threshold", 8.0))

        thin_margin = []
        high_fine = []
        stale_zombies = []
        top_winners = []

        for item in ledger.active_listings.values():
            markup = (item.sale_price / item.supplier_price) if item.supplier_price > 0 else 0.0
            wc_roi = ((item.sale_price - item.supplier_price) / item.supplier_price) if item.supplier_price > 0 else 0.0
            row = {
                "product_id": item.product_id,
                "sale_price": round(item.sale_price, 2),
                "supplier_price": round(item.supplier_price, 2),
                "markup": round(markup, 2),
                "working_cap_roi": round(wc_roi, 2),
                "orders": item.procured_orders,
                "cum_net_profit": round(item.cum_net_profit, 2),
                "cum_fine": round(item.cum_fine, 2),
                "listing_rating": round(item.listing_rating, 2),
                "days_without_sales": round(item.days_without_sales, 1),
            }
            if item.supplier_price > 0 and markup < min_markup:
                thin_margin.append(row)
            if item.cum_fine >= 8.0 or item.cum_net_profit < -5.0 or item.listing_rating < 3.6:
                high_fine.append(row)
            if item.days_without_sales >= stale_days:
                stale_zombies.append(row)
            if item.cum_net_profit > 0:
                top_winners.append(row)

        high_fine.sort(key=lambda r: r["cum_net_profit"] - r["cum_fine"])
        stale_zombies.sort(key=lambda r: r["days_without_sales"], reverse=True)
        top_winners.sort(key=lambda r: r["cum_net_profit"], reverse=True)

        return json.dumps(
            {
                "active_cached": len(ledger.active_listings),
                "low_or_negative_margin_count": len(thin_margin),
                "thin_margin_raise_price": thin_margin[:15],
                "bleeders_or_fined": high_fine[:15],
                "stale_zombies": stale_zombies[:15],
                "top_winners": top_winners[:10],
            },
            ensure_ascii=False,
        )

    if name == "compute_pricing_scenarios":
        cost = float(args.get("supplier_price", 0.0))
        scenarios = []
        for mult in (1.5, 2.0, 2.5, 3.0, 4.0, 6.0):
            p = round(cost * mult, 2)
            gp = round(p - cost, 2)
            margin = round(gp / p, 3) if p > 0 else 0.0
            scenarios.append({
                "markup": f"{mult:.1f}x",
                "sale_price": p,
                "unit_gross_profit": gp,
                "margin_pct": margin,
                "working_capital_roi": round(mult - 1.0, 2),
            })
        return json.dumps({"supplier_price": cost, "scenarios": scenarios}, ensure_ascii=False)

    if name == "query_memory_ledger":
        bad_sups = [
            {"supplier_id": sid, "incident_count": len(evs), "recent": evs[-3:]}
            for sid, evs in sorted(
                ledger.supplier_incidents.items(), key=lambda kv: len(kv[1]), reverse=True
            )[:10]
        ]
        return json.dumps(
            {
                "problematic_suppliers": bad_sups,
                "delisted_history_count": len(ledger.delisted_history),
                "recent_delisted": list(ledger.delisted_history.items())[-15:],
                "recent_anomalies": ledger.recent_anomalies[-10:],
            },
            ensure_ascii=False,
        )

    return json.dumps({"error": f"unknown sidecar tool: {name}"}, ensure_ascii=False)
