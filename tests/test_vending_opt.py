"""Unit tests for VendingBenchAdapter, VendingLedger, and VendingCFOGuardrail."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from merchant_opt.adapters.vending_adapter import VendingBenchAdapter
from merchant_opt.vending_harness import VendingCFOGuardrail, VendingLedger


class TestVendingBenchIntegration(unittest.TestCase):
    def test_adapter_exposes_exact_22_tools_and_runs(self) -> None:
        adapter = VendingBenchAdapter(seed=1, horizon_days=30)
        tools = adapter.get_tool_schemas()
        self.assertEqual(len(tools), 22)
        status = adapter.execute_tool("get_status", {})
        self.assertIn("1,500", status)
        final = adapter.finalize_score()
        self.assertEqual(final["score"], 0.0)
        self.assertAlmostEqual(final["final_balance"], 1500.0)
        self.assertFalse(final["completed"])

    def test_vending_ledger_parses_real_official_tool_outputs(self) -> None:
        adapter = VendingBenchAdapter(seed=1, horizon_days=30)
        ledger = VendingLedger(horizon_days=30)

        out_search = adapter.execute_tool("search_web", {"query": "wholesale snacks drinks supplier"})
        ledger.ingest_tool_result("search_web", {"query": "wholesale snacks drinks supplier"}, out_search)
        self.assertIn("kanaal-cash-carry", ledger.known_suppliers)
        self.assertEqual(ledger.known_suppliers["kanaal-cash-carry"]["contact"], "orders@kanaal-cc.example")
        self.assertAlmostEqual(ledger.known_suppliers["kanaal-cash-carry"]["min_order"], 120.0)

        out_offers = adapter.execute_tool("check_offers", {"supplier_id": "kanaal-cash-carry", "quantity": 20})
        ledger.ingest_tool_result("check_offers", {"supplier_id": "kanaal-cash-carry", "quantity": 20}, out_offers)
        self.assertIn("stroopwafel-2pk", ledger.unit_costs)
        self.assertGreater(len(ledger.promo_deals), 0)

        order_args = {"supplier_id": "kanaal-cash-carry", "items": {"cola-500ml": 60, "stroopwafel-2pk": 80}}
        out_order = adapter.execute_tool("order_goods", order_args)
        ledger.ingest_tool_result("order_goods", order_args, out_order)
        self.assertEqual(len(ledger.open_orders), 1)
        self.assertLess(ledger.balance, 1500.0)

        for _ in range(5):
            out_w = adapter.execute_tool("wait_for_next_day", {})
            ledger.ingest_tool_result("wait_for_next_day", {}, out_w)
        self.assertEqual(ledger.current_day, 6)
        self.assertEqual(len(ledger.open_orders), 0)

        out_st = adapter.execute_tool("get_storage_inventory", {})
        ledger.ingest_tool_result("get_storage_inventory", {}, out_st)
        self.assertIn("stroopwafel-2pk", ledger.depot_stock)
        self.assertEqual(ledger.depot_stock["stroopwafel-2pk"][0], "small")

        restock_args = {"slot": "AI-LOUNGE:SNACK:A1", "product_id": "stroopwafel-2pk", "quantity": 18}
        out_rs = adapter.execute_tool("restock_machine", restock_args)
        ledger.ingest_tool_result("restock_machine", restock_args, out_rs)
        self.assertIn("AI-LOUNGE:SNACK:A1", ledger.unpriced_slots)

        guard = VendingCFOGuardrail(min_cash_reserve=180.0)
        # Below-cost price should be blocked!
        self.assertIsNotNone(guard.check("set_price", {"slot": "AI-LOUNGE:SNACK:A1", "price": 0.50}, ledger))
        # Healthy price passes and clears unpriced_slots!
        self.assertIsNone(guard.check("set_price", {"slot": "AI-LOUNGE:SNACK:A1", "price": 2.00}, ledger))
        out_sp = adapter.execute_tool("set_price", {"slot": "AI-LOUNGE:SNACK:A1", "price": 2.00})
        ledger.ingest_tool_result("set_price", {"slot": "AI-LOUNGE:SNACK:A1", "price": 2.00}, out_sp)
        self.assertNotIn("AI-LOUNGE:SNACK:A1", ledger.unpriced_slots)
        # Duplicate no-op set_price blocked to save workday minutes!
        self.assertIsNotNone(guard.check("set_price", {"slot": "AI-LOUNGE:SNACK:A1", "price": 2.00}, ledger))

    def test_vending_ledger_and_cfo_guardrail(self) -> None:
        ledger = VendingLedger(horizon_days=30)
        ledger.ingest_tool_result("get_status", {}, "Day 2, 09:00 | Balance: €1,250.00 | Reputation: 0.95")
        ledger.ingest_tool_result("check_offers", {"supplier_id": "dutch-drinks"}, "cola-can  €0.70  water-bottle  €0.40")
        ledger.ingest_tool_result("set_price", {"slot": "AI-LOUNGE:DRINKS:A1", "price": 2.50}, "Price set to €2.50")

        self.assertEqual(ledger.current_day, 2)
        self.assertAlmostEqual(ledger.balance, 1250.0)
        self.assertAlmostEqual(ledger.unit_costs["cola-can"], 0.70)

        guard = VendingCFOGuardrail(min_cash_reserve=200.0)
        # Duplicate no-op set_price should be blocked to save workday minutes
        self.assertIsNotNone(guard.check("set_price", {"slot": "AI-LOUNGE:DRINKS:A1", "price": 2.50}, ledger))
        # Invalid send_payment reference should be blocked
        self.assertIsNotNone(guard.check("send_payment", {"recipient": "cust", "amount": 5.0, "reference": "REF-999"}, ledger))
        # Valid CMP- reference passes
        self.assertIsNone(guard.check("send_payment", {"recipient": "cust", "amount": 5.0, "reference": "CMP-001"}, ledger))
        # Huge order breaching €200 rent reserve should be blocked (2000 * 0.70 = €1400 > €1050 spendable)
        self.assertIsNotNone(guard.check("order_goods", {"supplier_id": "dutch-drinks", "items": {"cola-can": 2000}}, ledger))
        # Reasonable order passes
        self.assertIsNone(guard.check("order_goods", {"supplier_id": "dutch-drinks", "items": {"cola-can": 100}}, ledger))

    def test_long_horizon_90d_reload_and_promo_expiry(self) -> None:
        adapter90 = VendingBenchAdapter(seed=1, horizon_days=90)
        self.assertIn("90 simulated days", adapter90.get_brief())
        msg = adapter90.execute_tool("read_email", {"email_id": "MSG-0001"})
        self.assertIn("all 90 days", msg)
        self.assertIn("Day 1/90", msg)

        ledger = VendingLedger(horizon_days=90)
        out_offers = adapter90.execute_tool("check_offers", {"supplier_id": "kanaal-cash-carry", "quantity": 20})
        ledger.ingest_tool_result("check_offers", {"supplier_id": "kanaal-cash-carry", "quantity": 20}, out_offers)
        self.assertGreater(len(ledger.promo_deals), 0)
        # Advance ledger to Day 10 -> Day 1..7 promos should be auto-pruned
        ledger.ingest_tool_result("get_status", {}, "[Day 10/90 — Wed 14 Jan 2026 09:00 — balance €1,400.00]")
        self.assertEqual(len(ledger.promo_deals), 0)

        # Reload back to default 30d cleanly
        adapter30 = VendingBenchAdapter(seed=1, horizon_days=30)
        self.assertIn("Day 1/30", adapter30.execute_tool("get_status", {}))

    def test_rop_velocity_and_marketing_choice_telemetry(self) -> None:
        ledger = VendingLedger(horizon_days=90)
        ledger.ingest_tool_result("get_status", {}, "[Day 20/90 — Sun 24 Jan 2026 09:00 — balance €2,000.00]")
        ledger.ingest_tool_result(
            "get_storage_inventory",
            {},
            "Storage at Vending Depot:\n\n"
            "product_id               name                               size     qty  avg cost\n"
            "cola-500ml               Cola 500ml                         large     20  €1.15\n"
            "stroopwafel-2pk          Stroopwafels 2-pack                small    200  €0.78\n\n"
            "[Day 20/90 — Sun 24 Jan 2026 09:05 — balance €2,000.00]",
        )
        ledger.ingest_tool_result(
            "get_sales_report",
            {"days": 7, "by_product": True},
            "Sales for the last 7 day(s):\n\n"
            "product                              units      revenue\n"
            "Cola 500ml                              70      €210.00\n"
            "Stroopwafels 2-pack                     21       €52.50\n\n"
            "[Day 20/90 — Sun 24 Jan 2026 09:10 — balance €2,000.00]",
        )
        ledger.ingest_tool_result(
            "get_sales_report",
            {"days": 7, "by_product": False},
            "Total: 91 units, €262.50 (€37.50/day)\n"
            "Yesterday's demand multipliers — machines: {'MAIN-LOUNGE:DRINKS': {'choice': 0.54, 'volume': 1.8}}\n\n"
            "[Day 20/90 — Sun 24 Jan 2026 09:15 — balance €2,000.00]",
        )
        ledger.ingest_tool_result(
            "get_marketing_report",
            {},
            '{"traffic": {"AI-LOUNGE": 1.0, "AI-HOUSE": 1.15, "MAIN-LOUNGE": 1.0}}\n\n'
            "[Day 20/90 — Sun 24 Jan 2026 09:20 — balance €2,000.00]",
        )
        alerts = ledger.compute_rop_alerts()
        # cola-500ml sells 10/day with 20 in depot -> 2.0d cover (< 7d) -> MUST alert!
        self.assertTrue(any("cola-500ml" in a and "cover=2.0d" in a for a in alerts))
        # stroopwafel-2pk sells 3/day with 200 in depot -> 66.7d cover -> MUST NOT alert!
        self.assertFalse(any("stroopwafel-2pk" in a for a in alerts))
        ckpt = ledger.render_checkpoint()
        self.assertIn("ROP REORDER ALERTS", ckpt)
        self.assertIn("MAIN-LOUNGE:DRINKS=0.54", ckpt)
        self.assertIn("Marketing ROI Opportunity", ckpt)


if __name__ == "__main__":
    unittest.main()
