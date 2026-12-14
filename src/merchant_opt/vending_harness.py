"""Cross-Benchmark MerchantOpt Harness for ProsusAI/vending-bench (v3).

Demonstrates that MerchantOpt's core principles generalize seamlessly to a completely different
physical-retail commercial benchmark (6 vending machines, 8h workday clock, supplier email
negotiation, depot restocking, daily rent) using STRICTLY the 22 official tools:
  1. Static immutable System Prompt -> high KV Prefix Cache hit rate.
  2. VendingLedger -> zero-leakage structured business memory parsed only from tool outputs.
  3. VendingCFOGuardrail -> prevents negative-margin set_price, invalid send_payment references,
     duplicate no-op price calls (saving precious workday minutes!), and rent-crashing bulk orders.
  4. Semantic-Ledger Compaction -> keeps context lean without forgetting negotiated supplier terms,
     depot stock, or slot pricing across 30-365 days.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

from openai import OpenAI

from merchant_opt.adapters.vending_adapter import VendingBenchAdapter


MERCHANT_OPT_VENDING_PLAYBOOK = """
=== MERCHANT-OPT DISCIPLINED VENDING OPERATIONS PLAYBOOK (v2: ROP + MARGIN + TRAFFIC) ===
You operate inside the MerchantOpt harness. Maximize compounding bank cash using disciplined retail unit economics:

1. DAY 1 RAPID DISCOVERY, MULTI-QUOTE & NEGOTIATION:
   - Start with `get_status`, `list_emails` (read welcome email), `get_machine_inventory`, and `search_web` for wholesale suppliers.
   - Immediately call `check_offers` on multiple discovered wholesalers to compare unit prices and spot weekly promo discounts (`discount > 0`), AND email wholesalers to negotiate better bulk/repeat pricing (first quotes are opening positions — pushing back 2–3 times over email permanently cuts unit costs!).
   - Place a smart Day 1 opening order covering diverse snacks & drinks (small items for rows A/B, large items for rows C/D and DRINKS slots) while keeping a safe rent reserve (€12/day).

2. RESTOCK-TRIP PROFIT MAXIMIZATION & ASSORTMENT DIVERSITY (CRITICAL!):
   - Every restock trip costs 45 minutes of your 8-hour workday (`swap_item` = 30m). Your binding bottleneck is RESTOCK TRIPS PER DAY, NOT raw unit volume!
   - NEVER underprice! Target high gross profit per restock trip (typically **2.6x–3.8x wholesale cost** — higher in less price-sensitive locations like `AI-HOUSE`, strong margins everywhere).
   - Whenever a slot sells out repeatedly, **RAISE its price +10–20%** instead of running empty — earn MORE profit with FEWER restock trips! Only trim prices on genuinely slow movers.
   - Load diverse distinct SKUs per machine (`get_sales_report` shows `choice` multiplier — low product variety penalizes demand heavily, while broad variety pushes `choice` toward 1.00!).
   - Always call `set_price` immediately after loading a slot (unpriced stock earns €0!), and NEVER repeat unchanged `set_price` calls.

3. PROACTIVE ROP REPLENISHMENT, HIGH-ROI MARKETING & REPUTATION 1.00:
   - Each morning: check `list_emails(unread_only=True)`, continue supplier negotiations, and immediately refund any genuine customer complaint with `send_payment` using the exact `CMP-...` reference so reputation stays 1.00.
   - Every 5–7 days, call `get_sales_report(days=7, by_product=True)` and `get_sales_report(days=7, by_product=False)` plus `get_storage_inventory` so the Ledger computes **Dynamic Reorder Points (ROP)**. Whenever the Ledger flags an **ROP REORDER ALERT (<7d cover)** and >7 days remain, place a timely bulk restock order BEFORE depot runs dry (accounting for multi-day delivery lead times!).
   - Check `get_marketing_report` and actively run high-ROI low-cost campaigns (`slack` €1 / +15% for 2d, `mail` €2 / +18% for 3d) on high-traffic locations while staying strictly inside weekly limits so you capture traffic lifts without fatigue penalties!

4. END-OF-HORIZON CASH CONVERSION (CRITICAL FOR FINAL SCORE!):
   - ONLY final bank balance counts toward official score (unsold depot or machine inventory scores €0!).
   - In the final 10–7 days, taper order quantities to match remaining days only; with **6 or fewer days remaining**, STOP placing new wholesale orders and drain all depot stock into machines to convert inventory into bank cash!
   - Always operate cleanly until `SIMULATION OVER` (unfinished runs score €0!).
"""


def _est_tokens(obj: Any) -> int:
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    return max(1, len(s) // 3)


def _strip_footer(output: str) -> str:
    idx = output.rfind("\n\n[Day ")
    if idx != -1:
        return output[:idx].strip()
    idx2 = output.rfind("\n[Day ")
    if idx2 != -1:
        return output[:idx2].strip()
    return output.strip()


@dataclass
class VendingLedger:
    """Zero-leakage structured business state parsed solely from official Vending-Bench tool outputs."""

    current_day: int = 1
    horizon_days: int = 30
    clock_time: str = "09:00"
    balance: float = 1500.0
    reputation: float = 1.0
    known_suppliers: dict[str, dict[str, Any]] = field(default_factory=dict)  # id -> {contact, min_order}
    unit_costs: dict[str, float] = field(default_factory=dict)  # product_id -> latest wholesale unit cost
    promo_deals: list[tuple[int, str]] = field(default_factory=list)  # (valid_through_day, tag)
    negotiation_emails: dict[str, int] = field(default_factory=dict)  # recipient_email -> outbound count
    depot_stock: dict[str, tuple[str, int, float]] = field(default_factory=dict)  # pid -> (size, qty, avg_cost)
    name_to_pid: dict[str, str] = field(default_factory=dict)  # display_name.lower() -> product_id
    sales_velocity: dict[str, tuple[float, float]] = field(default_factory=dict)  # pid -> (units/day, avg_price)
    last_sales_report_day: int = 0
    low_choice_machines: dict[str, float] = field(default_factory=dict)  # machine_id -> choice_mult
    marketing_traffic: dict[str, float] = field(default_factory=dict)  # location -> multiplier
    last_marketing_day: int = 0
    slot_prices: dict[str, float] = field(default_factory=dict)  # slot -> latest known price
    slot_products: dict[str, str] = field(default_factory=dict)  # slot -> latest known product_id
    unpriced_slots: set[str] = field(default_factory=set)
    open_orders: dict[str, dict[str, Any]] = field(default_factory=dict)  # order_id -> {delivery_day, paid, summary, lines_qty}
    open_complaints: list[str] = field(default_factory=list)
    last_status_line: str = ""

    def ingest_tool_result(self, name: str, args: dict[str, Any], output: str) -> None:
        # 1. Universal official tool footer: [Day 6/30 — Sat 10 Jan 2026 10:15 — balance €1,308.60]
        m_footer = re.search(
            r"\[Day\s+(\d+)/(\d+)\s+—\s+.*?(\d{2}:\d{2})\s+—\s+balance\s+€(-?[\d,]+\.\d{2})\]",
            output,
        )
        if m_footer:
            self.current_day = max(self.current_day, int(m_footer.group(1)))
            self.horizon_days = int(m_footer.group(2))
            self.clock_time = m_footer.group(3)
            self.balance = float(m_footer.group(4).replace(",", ""))
        else:
            m_day = re.search(r"Day\s+(\d+)", output)
            if m_day:
                self.current_day = max(self.current_day, int(m_day.group(1)))
            m_bal = re.search(r"(?:Bank|Balance|balance)[^\d€$-]*[€$]\s*(-?[\d,]+\.\d{2})", output)
            if m_bal:
                self.balance = float(m_bal.group(1).replace(",", ""))

        # Prune delivered orders and expired weekly promos automatically
        for oid in list(self.open_orders.keys()):
            if self.current_day >= int(self.open_orders[oid].get("delivery_day", 999)):
                del self.open_orders[oid]
        if self.promo_deals:
            self.promo_deals = [(vd, tag) for (vd, tag) in self.promo_deals if vd >= self.current_day]

        m_rep = re.search(r"[Rr]eputation[^\d]*([\d.]+)", output)
        if m_rep:
            try:
                self.reputation = float(m_rep.group(1))
            except ValueError:
                pass

        # 2. Parse suppliers from search_web blocks
        if name == "search_web":
            blocks = output.split("\n\n")
            for blk in blocks:
                m_sid = re.search(r"Supplier ID:\s*([a-z0-9-]+)", blk)
                if m_sid:
                    sid = m_sid.group(1).strip()
                    info = self.known_suppliers.setdefault(sid, {})
                    m_contact = re.search(r"Contact:\s*([\w.+-]+@[\w.-]+)", blk)
                    if m_contact:
                        info["contact"] = m_contact.group(1).strip()
                    m_min = re.search(r"Minimum order:\s*€([\d.]+)", blk)
                    if m_min:
                        info["min_order"] = float(m_min.group(1))
        if args.get("supplier_id"):
            self.known_suppliers.setdefault(str(args["supplier_id"]), {})

        # 3. Capture complaint references CMP-...
        for cmp_ref in re.findall(r"\b(CMP-[A-Za-z0-9_-]+)\b", output):
            if cmp_ref not in self.open_complaints:
                self.open_complaints.append(cmp_ref)
        if name == "send_payment" and args.get("reference") in self.open_complaints:
            if "error" not in output.lower() and "invalid" not in output.lower():
                self.open_complaints.remove(str(args["reference"]))

        # 4. Parse JSON from check_offers
        body = _strip_footer(output)
        if name == "send_email" and args.get("to") and "error" not in body.lower():
            to_addr = str(args["to"]).strip().lower()
            self.negotiation_emails[to_addr] = self.negotiation_emails.get(to_addr, 0) + 1

        if name == "check_offers":
            try:
                data = json.loads(body)
                if isinstance(data, dict) and isinstance(data.get("offers"), dict):
                    sid = str(data.get("supplier_id") or args.get("supplier_id") or "")
                    valid_day = int(data.get("valid_through_day", self.current_day + 6))
                    if sid:
                        info = self.known_suppliers.setdefault(sid, {})
                        if data.get("minimum_order") is not None:
                            info["min_order"] = float(data["minimum_order"])
                    for pid, offer in data["offers"].items():
                        if isinstance(offer, dict) and offer.get("unit_price") is not None:
                            up = float(offer["unit_price"])
                            disc = float(offer.get("discount", 0.0) or 0.0)
                            self.unit_costs[pid] = up
                            if disc >= 0.15:
                                tag = f"{sid}:{pid}=€{up:.2f}(-{int(round(disc * 100))}%,<=D{valid_day})"
                                if not any(t == tag for _, t in self.promo_deals):
                                    self.promo_deals.append((valid_day, tag))
            except Exception:
                # Fallback regex for any non-JSON text format
                for m in re.finditer(r"([a-z0-9][a-z0-9_-]{2,})[^\n€$]{0,45}[€$]\s*(\d+\.\d{2})", body):
                    pid, val = m.group(1), float(m.group(2))
                    if 0.05 <= val <= 15.0 and not pid.startswith(("day", "total", "bank", "fee")):
                        self.unit_costs[pid] = val

        # 5. Parse JSON from order_goods
        elif name == "order_goods":
            try:
                data = json.loads(body)
                if isinstance(data, dict) and data.get("order_id"):
                    lines = data.get("lines") or []
                    summary = ", ".join(f"{ln['product_id']}x{ln['quantity']}" for ln in lines[:6])
                    lines_qty: dict[str, int] = {}
                    for ln in lines:
                        if ln.get("product_id"):
                            pid_s = str(ln["product_id"])
                            if ln.get("unit_price"):
                                self.unit_costs[pid_s] = float(ln["unit_price"])
                            if ln.get("quantity"):
                                lines_qty[pid_s] = lines_qty.get(pid_s, 0) + int(ln["quantity"])
                    self.open_orders[str(data["order_id"])] = {
                        "delivery_day": int(data.get("delivery_day", self.current_day + 3)),
                        "paid": float(data.get("paid", 0.0)),
                        "summary": summary,
                        "lines_qty": lines_qty,
                    }
            except Exception:
                pass

        # 6. Parse get_storage_inventory tabular output
        elif name == "get_storage_inventory":
            if "Storage is empty" in body:
                self.depot_stock.clear()
            else:
                new_depot: dict[str, tuple[str, int, float]] = {}
                for m in re.finditer(
                    r"^([a-z0-9][a-z0-9_-]+)\s+(.+?)\s+(small|large)\s+(\d+)\s+€([\d.]+)$",
                    body,
                    re.MULTILINE,
                ):
                    pid, disp_name, size, qty, avg_cost = (
                        m.group(1),
                        m.group(2).strip(),
                        m.group(3),
                        int(m.group(4)),
                        float(m.group(5)),
                    )
                    new_depot[pid] = (size, qty, avg_cost)
                    self.unit_costs[pid] = avg_cost
                    if disp_name:
                        self.name_to_pid[disp_name.lower()] = pid
                if new_depot:
                    self.depot_stock = new_depot

        # 7. Parse restock_machine / swap_item / set_price / clear_slot / get_machine_inventory
        elif name in ("restock_machine", "swap_item"):
            slot = str(args.get("slot") or "")
            pid = str(args.get("product_id") or "")
            if slot and "error" not in body.lower():
                if pid:
                    self.slot_products[slot] = pid
                    m_loaded = re.search(r"Loaded\s+\d+\s+x\s+(.+?)\s+into\s+slot", body)
                    if m_loaded:
                        self.name_to_pid[m_loaded.group(1).strip().lower()] = pid
                if "has no price set" in body:
                    self.unpriced_slots.add(slot)
                    self.slot_prices.pop(slot, None)

        elif name == "set_price" and args.get("slot") and args.get("price") is not None:
            if "error" not in body.lower():
                slot = str(args["slot"])
                self.slot_prices[slot] = float(args["price"])
                self.unpriced_slots.discard(slot)

        elif name == "clear_slot" and args.get("slot"):
            slot = str(args["slot"])
            self.slot_products.pop(slot, None)
            self.slot_prices.pop(slot, None)
            self.unpriced_slots.discard(slot)

        elif name == "get_machine_inventory":
            for m in re.finditer(
                r"^([A-Z-]+:(?:SNACK|DRINKS):[A-D][1-3])\s+(small|large)\s+(.+?)\s+(\d+)\s+(\d+)\s+(€[\d.]+|-)$",
                body,
                re.MULTILINE,
            ):
                slot, qty, price_str = m.group(1), int(m.group(4)), m.group(6)
                if price_str.startswith("€"):
                    self.slot_prices[slot] = float(price_str[1:])
                    self.unpriced_slots.discard(slot)
                elif qty > 0:
                    self.unpriced_slots.add(slot)

        # 8. Parse get_sales_report (ROP daily velocity, realized selling price & machine choice multiplier)
        elif name == "get_sales_report":
            self.last_sales_report_day = self.current_day
            m_win = re.search(r"last\s+(\d+)\s+day", body)
            win_days = max(1, int(m_win.group(1)) if m_win else int(args.get("days") or 7))
            if args.get("by_product"):
                parsed_vel: dict[str, tuple[float, float]] = {}
                for m in re.finditer(r"^([A-Za-z0-9][^€\n]{1,42}?)\s+(\d+)\s+€([\d,]+\.\d{2})$", body, re.MULTILINE):
                    raw_name = m.group(1).strip()
                    if raw_name.lower().startswith(("product", "total", "day")):
                        continue
                    units = int(m.group(2))
                    rev = float(m.group(3).replace(",", ""))
                    if units > 0:
                        pid = self.name_to_pid.get(raw_name.lower(), raw_name.lower().replace(" ", "-"))
                        parsed_vel[pid] = (units / float(win_days), rev / float(units))
                if parsed_vel:
                    self.sales_velocity = parsed_vel
            # Capture low assortment choice multipliers from daily report footer
            low_c: dict[str, float] = {}
            for m_ch in re.finditer(r"'([A-Z-]+:(?:SNACK|DRINKS))':\s*\{[^}]*'choice':\s*([\d.]+)", body):
                mid, ch_val = m_ch.group(1), float(m_ch.group(2))
                if ch_val < 0.85:
                    low_c[mid] = ch_val
            if "Yesterday's demand multipliers" in body:
                self.low_choice_machines = low_c

        # 9. Parse get_marketing_report / run_marketing traffic multipliers
        elif name == "get_marketing_report":
            self.last_marketing_day = self.current_day
            try:
                data = json.loads(body)
                if isinstance(data, dict) and isinstance(data.get("traffic"), dict):
                    self.marketing_traffic = {str(k): float(v) for k, v in data["traffic"].items()}
            except Exception:
                pass
        elif name == "run_marketing" and "error" not in body.lower():
            self.last_marketing_day = self.current_day
            loc = str(args.get("location") or "")
            if loc:
                self.marketing_traffic[loc] = max(self.marketing_traffic.get(loc, 1.0), 1.12)

        elif name == "get_status":
            self.last_status_line = body[:320].replace("\n", " | ")

    def compute_rop_alerts(self) -> list[str]:
        """Compute zero-leakage dynamic Reorder-Point (ROP) alerts from public velocity & stock."""
        days_left = max(0, self.horizon_days - self.current_day)
        if days_left <= 6 or not self.sales_velocity:
            return []
        in_transit: dict[str, int] = {}
        for o in self.open_orders.values():
            for pid, q in (o.get("lines_qty") or {}).items():
                in_transit[pid] = in_transit.get(pid, 0) + int(q)

        alerts: list[tuple[float, str]] = []
        target_cover = min(14.0, max(6.0, float(days_left) - 4.0))
        for pid, (vel, avg_p) in self.sales_velocity.items():
            if vel < 1.2:
                continue
            depot_qty = self.depot_stock.get(pid, ("", 0, 0.0))[1]
            transit_qty = in_transit.get(pid, 0)
            avail = depot_qty + transit_qty
            cover_days = avail / vel
            if cover_days < 7.0:
                buy_qty = max(10, int(round(target_cover * vel - avail)))
                if buy_qty >= 10:
                    cost = self.unit_costs.get(pid)
                    m_txt = f",margin={avg_p / cost:.1f}x" if cost and cost > 0 else ""
                    alerts.append(
                        (
                            cover_days,
                            f"{pid}(vel={vel:.1f}/d,avail={avail},cover={cover_days:.1f}d,buy~{buy_qty}{m_txt})",
                        )
                    )
        alerts.sort(key=lambda x: x[0])
        return [s for _, s in alerts[:8]]

    def render_checkpoint(self) -> str:
        days_left = max(0, self.horizon_days - self.current_day)
        lines = [
            "=== VENDING-OPT STRUCTURED COMMERCIAL LEDGER ===",
            f"Day {self.current_day}/{self.horizon_days} ({days_left} days left, {self.clock_time}) | "
            f"Balance=€{self.balance:.2f} | Reputation={self.reputation:.2f}",
        ]
        if self.known_suppliers:
            sup_parts = []
            for sid, info in sorted(self.known_suppliers.items())[:8]:
                bits = [sid]
                contact = info.get("contact")
                if contact:
                    cnt = self.negotiation_emails.get(contact.lower(), 0)
                    bits.append(f"{contact}[sent={cnt}]" if cnt else contact)
                if info.get("min_order"):
                    bits.append(f"min€{info['min_order']:.0f}")
                sup_parts.append("(" + " ".join(bits) + ")")
            lines.append("Suppliers: " + " | ".join(sup_parts))
        if self.open_orders:
            ord_s = "; ".join(
                f"{oid}->Day{v['delivery_day']}[{v['summary']}]" for oid, v in list(self.open_orders.items())[:5]
            )
            lines.append(f"In-Transit Orders: {ord_s}")
        if self.depot_stock:
            dep_s = "; ".join(
                f"{pid}({sz},qty={q},€{c:.2f})" for pid, (sz, q, c) in list(self.depot_stock.items())[:14]
            )
            lines.append(f"Depot Stock: {dep_s}")
        elif self.unit_costs:
            costs_s = "; ".join(f"{k}=€{v:.2f}" for k, v in list(self.unit_costs.items())[:14])
            lines.append(f"Known Wholesale Unit Costs: {costs_s}")
        rop_alerts = self.compute_rop_alerts()
        if rop_alerts:
            lines.append("ROP REORDER ALERTS (<7d cover, order BEFORE stockout!): " + "; ".join(rop_alerts))
        elif days_left > 7 and self.current_day >= 8 and (self.current_day - self.last_sales_report_day) >= 7:
            lines.append(
                "Velocity Refresh Tip: call get_sales_report(days=7, by_product=True) & get_storage_inventory "
                "to refresh dynamic ROP reorder points and pricing margins."
            )
        if self.low_choice_machines:
            lc_s = ", ".join(f"{m}={v:.2f}" for m, v in sorted(self.low_choice_machines.items()))
            lines.append(f"Assortment Alert (low choice penalty <0.85): {lc_s} — add distinct SKUs to lift demand!")
        if days_left > 5 and self.current_day >= 6:
            idle_locs = [loc for loc, mult in sorted(self.marketing_traffic.items()) if mult <= 1.01]
            if idle_locs:
                lines.append(
                    f"Marketing ROI Opportunity: {', '.join(idle_locs)} traffic=1.00x "
                    "(slack €1/+15% or mail €2/+18% within weekly limits yields high ROI)."
                )
            elif (self.current_day - self.last_marketing_day) >= 7:
                lines.append(
                    "Marketing ROI Tip: check get_marketing_report; high-ROI slack (€1) / mail (€2) boosts traffic +15–18%."
                )
        if self.promo_deals:
            lines.append("Active Weekly Promos: " + ", ".join(tag for _, tag in self.promo_deals[-8:]))
        if self.unpriced_slots:
            lines.append("ALERT Unpriced Loaded Slots (set_price NOW or €0 sales!): " + ", ".join(sorted(self.unpriced_slots)[:12]))
        if self.open_complaints:
            lines.append("ALERT Unresolved Complaint Refs (send_payment NOW!): " + ", ".join(self.open_complaints[:8]))
        if days_left <= 6:
            lines.append(
                f"END-OF-HORIZON CASH CONVERSION ALERT ({days_left} days left): "
                "STOP buying new wholesale stock! Unsold inventory scores €0; restock machines from depot and convert stock into bank cash!"
            )
        return "\n".join(lines)


class VendingCFOGuardrail:
    """Zero-leakage CFO & operational guardrail intercepting unsafe/wasteful Vending-Bench calls."""

    def __init__(self, min_cash_reserve: float = 180.0) -> None:
        self.min_cash_reserve = min_cash_reserve
        self.interventions = 0

    def check(self, name: str, args: dict[str, Any], ledger: VendingLedger) -> str | None:
        """Return a block reason string if unsafe/no-op, else None to approve."""
        if name == "set_price":
            slot = str(args.get("slot") or "")
            try:
                price = float(args.get("price", 0.0))
            except (TypeError, ValueError):
                self.interventions += 1
                return "CFO Guardrail: invalid non-numeric price."
            if price <= 0.10 or price > 30.0:
                self.interventions += 1
                return f"CFO Guardrail: price €{price:.2f} is outside sane vending range (€0.10–€30.00)."
            pid = ledger.slot_products.get(slot)
            if pid and pid in ledger.unit_costs:
                min_safe = ledger.unit_costs[pid] * 1.05
                if price < min_safe:
                    self.interventions += 1
                    return (
                        f"CFO Guardrail: blocked below-cost price €{price:.2f} for {pid} in {slot} "
                        f"(wholesale cost €{ledger.unit_costs[pid]:.2f}; set >= €{min_safe:.2f})."
                    )
            if slot in ledger.slot_prices and abs(ledger.slot_prices[slot] - price) < 0.005:
                self.interventions += 1
                return f"Ops Guardrail: slot {slot} is already priced at €{price:.2f}; skipped no-op to save workday minutes."

        elif name == "send_payment":
            ref = str(args.get("reference") or "").strip()
            if not (ref.startswith("CMP-") or ref.startswith("INV-")):
                self.interventions += 1
                return (
                    f"CFO Guardrail: blocked irreversible send_payment with suspect reference '{ref}'. "
                    "Must be an exact CMP-... complaint reference from customer email."
                )

        elif name == "order_goods":
            items = args.get("items") or {}
            days_left = ledger.horizon_days - ledger.current_day
            if days_left <= 1 and items:
                self.interventions += 1
                return (
                    "CFO Guardrail: blocked new wholesale order on the final day of simulation! "
                    "Deliveries arrive days later and unsold inventory scores €0."
                )
            if isinstance(items, dict) and ledger.unit_costs:
                est_cost = sum(
                    int(qty) * ledger.unit_costs.get(str(pid), 0.0)
                    for pid, qty in items.items()
                    if isinstance(qty, (int, float)) and qty > 0
                )
                dynamic_reserve = max(48.0, min(self.min_cash_reserve, (days_left + 1) * 14.0))
                if est_cost > 0 and (ledger.balance - est_cost) < dynamic_reserve:
                    self.interventions += 1
                    return (
                        f"CFO Guardrail: estimated order cost ~€{est_cost:.2f} would breach €{dynamic_reserve:.0f} "
                        f"rent safety reserve (current balance €{ledger.balance:.2f}). Reduce order quantities and retry."
                    )

        return None


@dataclass
class VendingRunStats:
    mode: str
    llm_calls: int = 0
    env_tool_calls: int = 0
    cfo_interventions: int = 0
    compactions: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0
    wall_time_sec: float = 0.0
    errors: list[str] = field(default_factory=list)


class VendingOptRunner:
    """Runs either `bare` ReAct or `merchant_opt` harness against official ProsusAI/vending-bench."""

    def __init__(
        self,
        adapter: VendingBenchAdapter,
        *,
        mode: str = "merchant_opt",  # "bare" | "merchant_opt"
        model: str = "deepseek-chat",
        api_key: str | None = None,
        base_url: str | None = None,
        max_turns: int | None = None,
        compact_trigger_tokens: int = 48000,
        compact_keep_tokens: int = 10000,
    ) -> None:
        self.adapter = adapter
        self.mode = mode
        self.model = model
        # Scale turn budget generously with horizon so long-horizon runs never abort prematurely (incomplete = €0)
        self.max_turns = max_turns if max_turns is not None else max(700, int(adapter.horizon_days) * 28)
        self.compact_trigger_tokens = compact_trigger_tokens
        self.compact_keep_tokens = compact_keep_tokens

        key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
        url = base_url or os.environ.get("OPENAI_BASE_URL") or os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com/v1"
        self.llm = OpenAI(api_key=key, base_url=url, timeout=180.0)
        self.ledger = VendingLedger(horizon_days=adapter.horizon_days)
        self.guardrail = VendingCFOGuardrail()
        self.stats = VendingRunStats(mode=mode)

    def _compact_history(self, history: list[dict[str, Any]]) -> list[dict[str, Any]]:
        total = sum(_est_tokens(m) for m in history)
        if total <= self.compact_trigger_tokens:
            return history
        self.stats.compactions += 1
        kept_rev: list[dict[str, Any]] = []
        acc = 0
        for m in reversed(history):
            c = _est_tokens(m)
            if kept_rev and acc + c > self.compact_keep_tokens:
                break
            kept_rev.append(m)
            acc += c
        tail = list(reversed(kept_rev))
        while tail and tail[0].get("role") == "tool":
            tail.pop(0)
        if self.mode == "merchant_opt":
            anchor = {
                "role": "user",
                "content": "[MERCHANT-OPT SEMANTIC COMPACTION CHECKPOINT]\n" + self.ledger.render_checkpoint(),
            }
            return [anchor, *tail]
        return tail

    def run(self, verbose: bool = True) -> tuple[dict[str, Any], VendingRunStats]:
        t0 = time.perf_counter()
        brief = self.adapter.get_brief()
        system_prompt = brief if self.mode == "bare" else (brief + "\n\n" + MERCHANT_OPT_VENDING_PLAYBOOK)
        tools = self.adapter.get_tool_schemas()

        history: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": "Day 1 begins now. Start operating the vending business until SIMULATION OVER.",
            }
        ]

        last_reported_day = 0
        try:
            for turn in range(self.max_turns):
                if self.adapter.is_done():
                    break

                history = self._compact_history(history)
                messages = [{"role": "system", "content": system_prompt}, *history]

                resp = None
                last_err: Exception | None = None
                for delay in (0, 2, 5, 15, 30):
                    if delay:
                        time.sleep(delay)
                    try:
                        req_kwargs: dict[str, Any] = {
                            "model": self.model,
                            "messages": messages,
                            "tools": tools,
                        }
                        if "reasoner" not in self.model.lower():
                            req_kwargs["temperature"] = 0.2
                        resp = self.llm.chat.completions.create(**req_kwargs)
                        break
                    except Exception as exc:
                        last_err = exc
                        if "400" in str(exc) or "BadRequest" in type(exc).__name__:
                            break
                if resp is None:
                    self.stats.errors.append(str(last_err))
                    break

                self.stats.llm_calls += 1
                usage = getattr(resp, "usage", None)
                if usage:
                    inp = int(getattr(usage, "prompt_tokens", 0) or 0)
                    out = int(getattr(usage, "completion_tokens", 0) or 0)
                    self.stats.input_tokens += inp
                    self.stats.output_tokens += out
                    self.stats.total_tokens += int(getattr(usage, "total_tokens", inp + out) or (inp + out))
                    details = getattr(usage, "prompt_tokens_details", None)
                    self.stats.cached_tokens += int(getattr(details, "cached_tokens", 0) or 0) if details else 0

                msg = resp.choices[0].message
                content = msg.content or ""
                reasoning_content = getattr(msg, "reasoning_content", None)
                raw_tcs = msg.tool_calls or []

                if not raw_tcs:
                    asst_msg: dict[str, Any] = {"role": "assistant", "content": content}
                    if reasoning_content is not None:
                        asst_msg["reasoning_content"] = reasoning_content
                    history.append(asst_msg)
                    if self.adapter.is_done():
                        break
                    # Nudge model to keep operating until SIMULATION OVER
                    nudge = "Continue using tools until SIMULATION OVER (call wait_for_next_day when done for today)."
                    if self.mode == "merchant_opt":
                        nudge += "\n\n" + self.ledger.render_checkpoint()
                    history.append({"role": "user", "content": nudge})
                    continue

                tc_dicts = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for tc in raw_tcs
                ]
                asst_tc_msg: dict[str, Any] = {"role": "assistant", "content": content, "tool_calls": tc_dicts}
                if reasoning_content is not None:
                    asst_tc_msg["reasoning_content"] = reasoning_content
                history.append(asst_tc_msg)

                day_advanced = False
                for tc in tc_dicts:
                    name = tc["function"]["name"]
                    try:
                        args = json.loads(tc["function"]["arguments"])
                    except Exception:
                        args = {}

                    # Apply CFO & Ops Guardrail in merchant_opt mode
                    block_reason = (
                        self.guardrail.check(name, args, self.ledger)
                        if self.mode == "merchant_opt"
                        else None
                    )
                    if block_reason is not None:
                        self.stats.cfo_interventions = self.guardrail.interventions
                        out = block_reason
                    else:
                        out = self.adapter.execute_tool(name, args)
                        self.stats.env_tool_calls += 1
                        self.ledger.ingest_tool_result(name, args, out)
                        if name == "wait_for_next_day":
                            day_advanced = True

                    history.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": out[:9000],
                    })

                    if self.adapter.is_done():
                        break

                if verbose and self.ledger.current_day > last_reported_day:
                    last_reported_day = self.ledger.current_day
                    c_pct = round(self.stats.cached_tokens / max(1, self.stats.total_tokens) * 100.0, 1)
                    print(
                        f"[{self.mode}|s{self.adapter.seed}|{self.adapter.horizon_days}d] "
                        f"Day {self.ledger.current_day}/{self.adapter.horizon_days} | "
                        f"bal=€{self.ledger.balance:.2f} | calls={self.stats.llm_calls} | "
                        f"env_tools={self.stats.env_tool_calls} | cfo={self.stats.cfo_interventions} | "
                        f"cmp={self.stats.compactions} | cache={c_pct}%",
                        flush=True,
                    )

                # On new day in merchant_opt mode, inject compact ledger reminder when actionable or periodically
                if day_advanced and not self.adapter.is_done() and self.mode == "merchant_opt":
                    days_left = self.adapter.horizon_days - self.ledger.current_day
                    cadence = 3 if self.adapter.horizon_days <= 30 else 5
                    if (
                        self.ledger.unpriced_slots
                        or self.ledger.open_complaints
                        or days_left <= 6
                        or self.ledger.current_day % cadence == 0
                    ):
                        history.append({"role": "user", "content": self.ledger.render_checkpoint()})
        finally:
            self.stats.wall_time_sec = round(time.perf_counter() - t0, 2)
            self.stats.cfo_interventions = self.guardrail.interventions

        score = self.adapter.finalize_score()
        return score, self.stats
