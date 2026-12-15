"""Unit tests for all 5 MerchantOpt commercial agent optimization middlewares."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from merchant_opt.config import HarnessConfig
from merchant_opt.guardrail import audit_tool_calls
from merchant_opt.ledger import CommercialLedger
from merchant_opt.obs_parser import normalize_observation
from merchant_opt.sidecar_tools import execute_sidecar_tool
from merchant_opt.triage import EventTriageController
from merchant_opt.watchdog import MeltdownWatchdog


class TestMerchantOptMiddlewares(unittest.TestCase):
    def _sample_obs(
        self,
        day: int = 1,
        hour: int = 0,
        active: int = 40,
        balance: float = 1800.0,
        deposit: float = 1000.0,
        net_assets: float = 3000.0,
        cum_fine: float = 0.0,
        shop_score: float = 4.1,
        delisted: int = 0,
        price_loss: int = 0,
    ) -> dict:
        return {
            "tick": {"step": (day - 1) * 24 + hour, "day": day, "hour": hour},
            "cash": {
                "balance": balance,
                "deposit_pool": deposit,
                "in_transit": 100.0,
                "receivable": 100.0,
                "net_assets": net_assets,
                "cumulative_fine": cum_fine,
            },
            "supply": {
                "listings": {"active": active, "max": 50, "free_slots": 50 - active},
                "current_risks": {
                    "supplier_delisted": delisted,
                    "timeout_risk": 0,
                    "price_loss_risk": price_loss,
                },
                "new_risks_since_last_observation": {
                    "supplier_delist": delisted,
                    "price_change": price_loss,
                    "timeout_risk": 0,
                },
            },
            "shop": {"score": shop_score, "stars": 4},
        }

    def test_ledger_and_sidecar_portfolio_analysis(self) -> None:
        ledger = CommercialLedger()
        ledger.ingest_observation(self._sample_obs(day=10, active=2, net_assets=3250.0))
        ledger.ingest_tool_result(
            "query_my_listings",
            {},
            json.dumps({
                "columns": [
                    "product_id", "name", "sale_price", "supplier_price", "supplier_ship_hours",
                    "supplier_logistics_hours", "procured_orders", "cum_gross_profit",
                    "cum_net_profit", "cum_fine", "listing_rating",
                ],
                "rows": [
                    ["p_good", "Good Item", 100.0, 60.0, 12, 24, 20, 800.0, 780.0, 0.0, 4.6],
                    ["p_bad", "Bad Item", 52.0, 50.0, 48, 36, 5, 10.0, -35.0, 25.0, 3.1],
                ],
                "count": 2,
            }),
        )
        brief = ledger.render_compact_brief()
        self.assertIn("p_bad", brief)
        self.assertIn("p_good", brief)

        out = json.loads(execute_sidecar_tool("analyze_portfolio_health", {"min_markup": 1.50}, ledger))
        self.assertEqual(out["low_or_negative_margin_count"], 1)
        self.assertEqual(out["bleeders_or_fined"][0]["product_id"], "p_bad")
        self.assertEqual(out["top_winners"][0]["product_id"], "p_good")

        pricing = json.loads(execute_sidecar_tool("compute_pricing_scenarios", {"supplier_price": 50.0}, ledger))
        self.assertEqual(len(pricing["scenarios"]), 6)

    def test_cfo_guardrail_blocks_negative_margin_and_duplicates(self) -> None:
        cfg = HarnessConfig(min_markup_ratio=1.10)
        ledger = CommercialLedger()
        ledger.ingest_tool_result(
            "search_products",
            {},
            json.dumps({
                "items": {
                    "columns": ["product_id", "name", "supplier_id", "supplier_price"],
                    "rows": [["p_001", "Widget", "sup_1", 100.0]],
                }
            }),
        )
        # Attempt to list below supplier cost (95 < 110 floor)
        calls = [{
            "id": "call_1",
            "type": "function",
            "function": {
                "name": "list_product",
                "arguments": json.dumps({"items": [{"product_id": "p_001", "sale_price": 95.0}]}),
            },
        }]
        res = audit_tool_calls(calls, ledger, cfg)
        self.assertEqual(len(res.approved_calls), 0)
        self.assertEqual(len(res.blocked_results), 1)
        self.assertGreater(res.interventions, 0)

    def test_triage_skips_calm_ticks_and_wakes_on_risk(self) -> None:
        cfg = HarnessConfig(periodic_review_days=3)
        ledger = CommercialLedger()
        triage = EventTriageController(cfg)

        # Day 1 empty shelf -> BOOTSTRAP
        d1 = triage.decide(self._sample_obs(day=1, active=0), ledger)
        self.assertTrue(d1.invoke_llm)
        self.assertEqual(d1.mode, "BOOTSTRAP")

        # Day 2 calm tick -> SKIP
        d2 = triage.decide(self._sample_obs(day=2, active=42), ledger)
        self.assertFalse(d2.invoke_llm)
        self.assertEqual(d2.mode, "SKIP")

        # Day 2 hour 12 sudden supplier delist -> URGENT_RISK
        d2_risk = triage.decide(self._sample_obs(day=2, hour=12, active=42, delisted=1), ledger)
        self.assertTrue(d2_risk.invoke_llm)
        self.assertEqual(d2_risk.mode, "URGENT_RISK")

    def test_obs_text_parser_extracts_exact_fields(self) -> None:
        raw_obs = {
            "tick": {"step": 24, "day": 2, "hour": 0},
            "text": (
                "Day 2, Hour 0 (2025-06-02T00:00:00)\n\n"
                "Orders:\n"
                "changes since last observation: total 3 / ordered 1 / insufficient_balance 2 / delivered 0\n\n"
                "Supply & listings:\n"
                "Shelf utilization: active 42 / max 50 / free 8\n\n"
                "events since last observation: price_changes 1 / supplier_delists 2 / timeouts 0 / stockouts 0\n"
                "current risks: supplier_delisted 2 / timeout_risk 1 / price_loss_risk 0\n"
                "new risks since last observation: supplier_delist 2 / price_change 1 / timeout_risk 0\n\n"
                "Cash:\n"
                "balance 1850.50 / deposit_pool 995.00 / in_transit 200.00 / receivable 150.00 / net_assets 3195.50 / cumulative_fine 5.00\n\n"
                "Shop:\n"
                "score 4.15 / stars 4★\n"
            ),
        }
        parsed = normalize_observation(raw_obs)
        self.assertEqual(parsed["supply"]["listings"]["active"], 42)
        self.assertEqual(parsed["supply"]["current_risks"]["supplier_delisted"], 2)
        self.assertEqual(parsed["supply"]["current_risks"]["timeout_risk"], 1)
        self.assertAlmostEqual(parsed["cash"]["balance"], 1850.50)
        self.assertAlmostEqual(parsed["cash"]["net_assets"], 3195.50)
        self.assertAlmostEqual(parsed["cash"]["deposit_pool"], 995.00)
        self.assertAlmostEqual(parsed["shop"]["score"], 4.15)

    def test_watchdog_flags_deposit_and_drawdown(self) -> None:
        ledger = CommercialLedger()
        ledger.ingest_observation(self._sample_obs(day=1, net_assets=3000.0, deposit=1000.0, cum_fine=0.0))
        ledger.ingest_observation(self._sample_obs(day=9, net_assets=2800.0, deposit=760.0, cum_fine=35.0, shop_score=3.6))
        alerts = MeltdownWatchdog().evaluate(ledger)
        joined = "\n".join(alerts)
        self.assertIn("DEPOSIT ALERT", joined)
        self.assertIn("5-STAR RATING PUSH", joined)
        self.assertIn("DRAWDOWN ALERT", joined)

    def test_triage_does_not_starve_periodic_review_after_urgent_risk(self) -> None:
        cfg = HarnessConfig(periodic_review_days=3)
        ledger = CommercialLedger()
        triage = EventTriageController(cfg)
        # Day 1 bootstrap
        self.assertEqual(triage.decide(self._sample_obs(day=1, active=0), ledger).mode, "BOOTSTRAP")
        # Day 3 urgent supply delist must NOT reset last_periodic_review_day
        self.assertEqual(triage.decide(self._sample_obs(day=3, active=40, delisted=1), ledger).mode, "URGENT_RISK")
        # Day 4 (1 + 3 = 4) must still trigger PERIODIC_REVIEW
        self.assertEqual(triage.decide(self._sample_obs(day=4, active=40, delisted=0), ledger).mode, "PERIODIC_REVIEW")

    def test_merchantbench_adapter_matches_official_sdk_contract(self) -> None:
        from merchant_opt.adapters.merchantbench_adapter import MerchantBenchAdapter

        class _FakeOfficialClient:
            def __init__(self) -> None:
                self.acted_messages: list[dict] = []

            def observation(self) -> dict:
                return {"brief": "Official MerchantBench Brief", "tick": {"day": 1, "hour": 0}}

            def tools(self) -> list[dict]:
                return [{"type": "function", "function": {"name": "query_my_listings"}}]

            def act(self, assistant_message: dict) -> dict:
                self.acted_messages.append(assistant_message)
                tc_name = assistant_message["tool_calls"][0]["function"]["name"]
                return {"ok": True, "tool_results": [{"name": tc_name, "content": "{}"}], "done": tc_name == "end_of_step"}

        fake = _FakeOfficialClient()
        adapter = MerchantBenchAdapter("http://localhost:5050", "run_1", "agent_0", client=fake)
        self.assertEqual(adapter.get_brief(), "Official MerchantBench Brief")
        self.assertEqual(len(adapter.get_tool_schemas()), 1)
        out = json.loads(adapter.execute_tool("query_my_listings", {"page": 1}))
        self.assertTrue(out["ok"])
        self.assertFalse(adapter.is_done())
        adapter.execute_tool("end_of_step", {"summary": "ok"})
        self.assertTrue(adapter.is_done())
        self.assertEqual(len(fake.acted_messages), 2)

    def test_cfo_guardrail_handles_malformed_price_adjust_cap_and_partial_warnings(self) -> None:
        cfg = HarnessConfig(min_markup_ratio=1.15, max_markup_ratio=10.0)
        ledger = CommercialLedger()
        ledger.ingest_tool_result(
            "search_products",
            {},
            json.dumps({
                "items": {
                    "columns": ["product_id", "name", "supplier_id", "supplier_price"],
                    "rows": [
                        ["p_ok", "Good", "s1", 10.0],
                        ["p_bad_str", "BadStr", "s1", 10.0],
                    ],
                }
            }),
        )
        # Mixed batch: valid item + malformed string price -> approves p_ok, records partial_warnings without crashing!
        mixed_calls = [{
            "id": "call_mix",
            "type": "function",
            "function": {
                "name": "list_product",
                "arguments": json.dumps({
                    "items": [
                        {"product_id": "p_ok", "sale_price": 25.0},
                        {"product_id": "p_bad_str", "sale_price": "¥50"},
                    ]
                }),
            },
        }]
        res = audit_tool_calls(mixed_calls, ledger, cfg)
        self.assertEqual(len(res.approved_calls), 1)
        self.assertIn("call_mix", res.partial_warnings)
        self.assertEqual(res.interventions, 1)

        # adjust_price must also enforce max_markup_ratio (10x * 10 = 100 -> 999 blocked!)
        adj_calls = [{
            "id": "call_adj",
            "type": "function",
            "function": {
                "name": "adjust_price",
                "arguments": json.dumps({"items": [{"product_id": "p_ok", "new_price": 999.0}]}),
            },
        }]
        res_adj = audit_tool_calls(adj_calls, ledger, cfg)
        self.assertEqual(len(res_adj.approved_calls), 0)
        self.assertEqual(len(res_adj.blocked_results), 1)

    def test_ledger_ignores_failed_mutation_results(self) -> None:
        ledger = CommercialLedger()
        # Whole-call error must not create phantom listings
        ledger.ingest_tool_result(
            "list_product",
            {"items": [{"product_id": "p_err", "sale_price": 50.0}]},
            json.dumps({"error": "out of stock"}),
        )
        self.assertNotIn("p_err", ledger.active_listings)

        # Per-item failure only omits failed SKU, keeps succeeded SKU
        ledger.ingest_tool_result(
            "list_product",
            {"items": [{"product_id": "p_ok", "sale_price": 50.0}, {"product_id": "p_fail", "sale_price": 60.0}]},
            json.dumps({"ok": True, "failed": [{"product_id": "p_fail", "reason": "delisted"}]}),
        )
        self.assertIn("p_ok", ledger.active_listings)
        self.assertNotIn("p_fail", ledger.active_listings)

    def test_playbook_accurately_reflects_auto_hygiene_toggle(self) -> None:
        from merchant_opt.agent import build_merchant_playbook

        pb_off = build_merchant_playbook(enable_auto_hygiene=False)
        pb_on = build_merchant_playbook(enable_auto_hygiene=True)
        self.assertIn("Auto-Hygiene is OFF", pb_off)
        self.assertIn("Auto-Hygiene is ENABLED", pb_on)


if __name__ == "__main__":
    unittest.main()
