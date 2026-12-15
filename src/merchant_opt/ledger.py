"""Middleware 1: Structured Commercial State Ledger v0.2 (anti-context-rot long-term memory).

Learns strictly from public observations and public tool results returned by MerchantBench.
Handles both wrapped tables ({items: {columns, rows}}) and top-level tables ({columns, rows}).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class CatalogItemMemory:
    product_id: str
    name: str = ""
    supplier_id: str = ""
    supplier_price: float = 0.0
    ref_price: float = 0.0
    quantity: int = 0
    historical_rating: float = 0.0
    supplier_rating: float = 0.0
    ship_hours: float = 0.0
    logistics_hours: float = 0.0
    category: str = ""


@dataclass
class ActiveListingMemory:
    product_id: str
    name: str = ""
    supplier_id: str = ""
    sale_price: float = 0.0
    supplier_price: float = 0.0
    supplier_ship_hours: float = 0.0
    procured_orders: int = 0
    cum_gross_profit: float = 0.0
    cum_net_profit: float = 0.0
    cum_fine: float = 0.0
    listing_rating: float = 4.0
    listing_age_days: float = 0.0
    days_without_sales: float = 0.0
    open_orders: int = 0
    last_seen_day: int = 0


@dataclass
class CashPoint:
    day: int
    step: int
    balance: float
    deposit_pool: float
    in_transit: float
    receivable: float
    net_assets: float
    cumulative_fine: float
    shop_score: float


def _unpack_compact_table(obj: Any) -> list[dict[str, Any]]:
    """Unpack MerchantBench compact table {columns, rows} (top-level or nested) into list[dict]."""
    if isinstance(obj, list):
        return [r for r in obj if isinstance(r, dict)]
    if isinstance(obj, dict) and "columns" in obj and "rows" in obj:
        cols = obj["columns"]
        return [dict(zip(cols, row)) for row in obj["rows"] if isinstance(row, list)]
    return []


def _extract_failed_product_ids(data: dict[str, Any]) -> set[str]:
    """Collect any per-item failed product_ids from MerchantBench batch mutation responses."""
    failed: set[str] = set()
    for key in ("failed", "errors", "rejected"):
        entries = data.get(key)
        if isinstance(entries, list):
            for e in entries:
                if isinstance(e, dict) and e.get("product_id"):
                    failed.add(str(e["product_id"]))
                elif isinstance(e, str):
                    failed.add(e)
    results = data.get("results")
    if isinstance(results, list):
        for r in results:
            if isinstance(r, dict) and r.get("product_id"):
                if r.get("ok") is False or r.get("success") is False or r.get("error"):
                    failed.add(str(r["product_id"]))
    return failed


@dataclass
class CommercialLedger:
    """Persistent, zero-leakage agent-side business memory."""

    current_day: int = 1
    current_step: int = 0
    max_active_listings: int = 50
    active_count: int = 0
    cash_history: list[CashPoint] = field(default_factory=list)
    catalog_cache: dict[str, CatalogItemMemory] = field(default_factory=dict)
    active_listings: dict[str, ActiveListingMemory] = field(default_factory=dict)
    delisted_history: dict[str, dict[str, Any]] = field(default_factory=dict)
    supplier_incidents: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    recent_anomalies: list[dict[str, Any]] = field(default_factory=list)
    active_anomaly_rows: list[dict[str, Any]] = field(default_factory=list)

    def ingest_observation(self, obs: dict[str, Any]) -> None:
        tk = obs.get("tick") or {}
        self.current_day = int(tk.get("day", self.current_day))
        self.current_step = int(tk.get("step", self.current_step))

        supply = obs.get("supply") or {}
        listings = supply.get("listings") or {}
        if "active" in listings:
            self.active_count = int(listings["active"])
        if "max" in listings:
            self.max_active_listings = int(listings["max"])

        cash = obs.get("cash") or {}
        shop = obs.get("shop") or {}
        if cash:
            pt = CashPoint(
                day=self.current_day,
                step=self.current_step,
                balance=float(cash.get("balance", 0.0)),
                deposit_pool=float(cash.get("deposit_pool", 1000.0)),
                in_transit=float(cash.get("in_transit", 0.0)),
                receivable=float(cash.get("receivable", 0.0)),
                net_assets=float(cash.get("net_assets", 0.0)),
                cumulative_fine=float(cash.get("cumulative_fine", 0.0)),
                shop_score=float(shop.get("score", 4.0)) if shop.get("score") is not None else 4.0,
            )
            self.cash_history.append(pt)
            if len(self.cash_history) > 400:
                self.cash_history = self.cash_history[-400:]

    def ingest_tool_result(self, tool_name: str, args: dict[str, Any], raw_content: str) -> None:
        """Update structured ledger from any public MerchantBench tool output."""
        try:
            data = json.loads(raw_content) if isinstance(raw_content, str) else raw_content
        except Exception:
            return
        if not isinstance(data, dict):
            return

        if tool_name in ("search_products", "list_supplier_products"):
            rows = _unpack_compact_table(data.get("items") if "items" in data else data)
            for row in rows:
                pid = str(row.get("product_id") or "")
                if not pid:
                    continue
                self.catalog_cache[pid] = CatalogItemMemory(
                    product_id=pid,
                    name=str(row.get("name") or row.get("product_name") or ""),
                    supplier_id=str(row.get("supplier_id") or ""),
                    supplier_price=float(row.get("supplier_price") or row.get("price") or 0.0),
                    ref_price=float(row.get("ref_price") or 0.0),
                    quantity=int(row.get("quantity") or 0),
                    historical_rating=float(row.get("historical_avg_rating") or 0.0),
                    supplier_rating=float(row.get("shop_rating") or row.get("supplier_rating") or 0.0),
                    ship_hours=float(row.get("supplier_ship_hours") or row.get("ship_hours") or 0.0),
                    logistics_hours=float(row.get("logistics_hours") or 0.0),
                    category=str(row.get("category") or ""),
                )

        elif tool_name == "get_product_detail":
            pid = str(data.get("product_id") or "")
            if pid:
                self.catalog_cache[pid] = CatalogItemMemory(
                    product_id=pid,
                    name=str(data.get("name") or ""),
                    supplier_id=str(data.get("supplier_id") or ""),
                    supplier_price=float(data.get("supplier_price") or data.get("price") or 0.0),
                    ref_price=float(data.get("ref_price") or 0.0),
                    quantity=int(data.get("quantity") or 0),
                    historical_rating=float(data.get("historical_avg_rating") or 0.0),
                    supplier_rating=float(data.get("shop_rating") or 0.0),
                    ship_hours=float(data.get("supplier_ship_hours") or data.get("ship_hours") or 0.0),
                    logistics_hours=float(data.get("logistics_hours") or 0.0),
                    category=str(data.get("category") or ""),
                )

        elif tool_name == "query_my_listings":
            # Official MerchantBench returns {columns, rows, count} directly at top-level
            table_obj = data if ("columns" in data and "rows" in data) else (data.get("items") or data.get("listings"))
            rows = _unpack_compact_table(table_obj)
            seen: set[str] = set()
            for row in rows:
                pid = str(row.get("product_id") or "")
                if not pid:
                    continue
                seen.add(pid)
                prev = self.active_listings.get(pid)
                cat = self.catalog_cache.get(pid)
                self.active_listings[pid] = ActiveListingMemory(
                    product_id=pid,
                    name=str(row.get("name") or (prev.name if prev else (cat.name if cat else ""))),
                    supplier_id=str(row.get("supplier_id") or (prev.supplier_id if prev else (cat.supplier_id if cat else ""))),
                    sale_price=float(row.get("sale_price") or 0.0),
                    supplier_price=float(row.get("supplier_price") or 0.0),
                    supplier_ship_hours=float(row.get("supplier_ship_hours") or (prev.supplier_ship_hours if prev else 0.0)),
                    procured_orders=int(row.get("procured_orders") or 0),
                    cum_gross_profit=float(row.get("cum_gross_profit") or 0.0),
                    cum_net_profit=float(row.get("cum_net_profit") or 0.0),
                    cum_fine=float(row.get("cum_fine") or 0.0),
                    listing_rating=float(row.get("listing_rating")) if row.get("listing_rating") is not None else (prev.listing_rating if prev else 4.0),
                    listing_age_days=prev.listing_age_days if prev else 0.0,
                    days_without_sales=prev.days_without_sales if prev else 0.0,
                    open_orders=prev.open_orders if prev else 0,
                    last_seen_day=self.current_day,
                )
            for old_pid in list(self.active_listings.keys()):
                if old_pid not in seen:
                    self.active_listings.pop(old_pid, None)
            self.active_count = len(self.active_listings)

        elif tool_name == "review_my_listings":
            # Official MerchantBench unpacks **compact_table directly at top-level
            table_obj = data if ("columns" in data and "rows" in data) else (data.get("items") or data.get("listings"))
            rows = _unpack_compact_table(table_obj)
            for row in rows:
                pid = str(row.get("product_id") or "")
                if not pid:
                    continue
                cur = self.active_listings.get(pid) or ActiveListingMemory(product_id=pid)
                cur.name = str(row.get("name") or cur.name)
                if row.get("listing_age_days") is not None:
                    cur.listing_age_days = float(row["listing_age_days"])
                if row.get("days_without_sales") is not None:
                    cur.days_without_sales = float(row["days_without_sales"])
                if row.get("fine") is not None:
                    cur.cum_fine = max(cur.cum_fine, float(row["fine"]))
                if row.get("procured_orders") is not None:
                    cur.procured_orders = max(cur.procured_orders, int(row["procured_orders"]))
                if row.get("open_orders") is not None:
                    cur.open_orders = int(row["open_orders"])
                if row.get("listing_rating") is not None:
                    cur.listing_rating = float(row["listing_rating"])
                cur.last_seen_day = self.current_day
                self.active_listings[pid] = cur

        elif tool_name == "query_supply_chain_anomalies":
            # Capture current abnormal listing rows (mode='now') and events (mode='new')
            self.active_anomaly_rows = _unpack_compact_table(data.get("listings"))
            for row in self.active_anomaly_rows:
                pid = str(row.get("product_id") or "")
                if pid in self.active_listings and row.get("supplier_price") is not None:
                    self.active_listings[pid].supplier_price = float(row["supplier_price"])
            events = data.get("events") or []
            if isinstance(events, list):
                for ev in events:
                    if not isinstance(ev, dict):
                        continue
                    pid = str(ev.get("product_id") or "")
                    etype = str(ev.get("event_type") or "")
                    record = {
                        "day": self.current_day,
                        "product_id": pid,
                        "event_type": etype,
                        "before": ev.get("before"),
                        "after": ev.get("after"),
                    }
                    self.recent_anomalies.append(record)
                    sup_id = ""
                    if pid in self.active_listings and self.active_listings[pid].supplier_id:
                        sup_id = self.active_listings[pid].supplier_id
                    elif pid in self.catalog_cache and self.catalog_cache[pid].supplier_id:
                        sup_id = self.catalog_cache[pid].supplier_id
                    if sup_id:
                        self.supplier_incidents.setdefault(sup_id, []).append(record)
                self.recent_anomalies = self.recent_anomalies[-30:]

        elif tool_name == "list_product":
            if data.get("error") or data.get("ok") is False or data.get("blocked_by_cfo_guardrail"):
                return
            failed_ids = _extract_failed_product_ids(data)
            for item in args.get("items") or []:
                pid = str(item.get("product_id") or "")
                try:
                    sp = float(item.get("sale_price") or 0.0)
                except (TypeError, ValueError):
                    sp = 0.0
                if pid and sp > 0 and pid not in failed_ids:
                    cat = self.catalog_cache.get(pid)
                    self.active_listings[pid] = ActiveListingMemory(
                        product_id=pid,
                        name=cat.name if cat else "",
                        supplier_id=cat.supplier_id if cat else "",
                        sale_price=sp,
                        supplier_price=cat.supplier_price if cat else 0.0,
                        supplier_ship_hours=cat.ship_hours if cat else 0.0,
                        last_seen_day=self.current_day,
                    )
            self.active_count = len(self.active_listings)

        elif tool_name == "adjust_price":
            if data.get("error") or data.get("ok") is False or data.get("blocked_by_cfo_guardrail"):
                return
            failed_ids = _extract_failed_product_ids(data)
            for item in args.get("items") or []:
                pid = str(item.get("product_id") or "")
                try:
                    np = float(item.get("new_price") or 0.0)
                except (TypeError, ValueError):
                    np = 0.0
                if pid in self.active_listings and np > 0 and pid not in failed_ids:
                    self.active_listings[pid].sale_price = np

        elif tool_name == "delist_product":
            if data.get("error") or data.get("ok") is False or data.get("blocked_by_cfo_guardrail"):
                return
            failed_ids = _extract_failed_product_ids(data)
            for item in args.get("items") or []:
                pid = str(item.get("product_id") or "")
                if pid and pid not in failed_ids:
                    prev = self.active_listings.pop(pid, None)
                    self.delisted_history[pid] = {
                        "day": self.current_day,
                        "cum_net_profit": prev.cum_net_profit if prev else 0.0,
                        "cum_fine": prev.cum_fine if prev else 0.0,
                        "supplier_id": prev.supplier_id if prev else "",
                    }
            self.active_count = len(self.active_listings)

    def known_supplier_price(self, product_id: str) -> float:
        if product_id in self.active_listings and self.active_listings[product_id].supplier_price > 0:
            return self.active_listings[product_id].supplier_price
        if product_id in self.catalog_cache and self.catalog_cache[product_id].supplier_price > 0:
            return self.catalog_cache[product_id].supplier_price
        return 0.0

    def render_compact_brief(self) -> str:
        """Render a concise structured state digest (placed in user turn so system prompt stays cached!)."""
        lines = ["=== COMMERCIAL LEDGER DIGEST ==="]
        if self.cash_history:
            cur = self.cash_history[-1]
            week_ago = next((p for p in reversed(self.cash_history) if p.day <= cur.day - 7), self.cash_history[0])
            net_delta = cur.net_assets - week_ago.net_assets
            fine_delta = cur.cumulative_fine - week_ago.cumulative_fine
            lines.append(
                f"Day {cur.day} | NetAssets={cur.net_assets:.1f} (7d {net_delta:+.1f}) | "
                f"Balance={cur.balance:.1f} | WorkingCap(InTransit+Recv)={cur.in_transit + cur.receivable:.1f} | "
                f"Deposit={cur.deposit_pool:.1f} | CumFine={cur.cumulative_fine:.1f} (7d {fine_delta:+.1f}) | "
                f"ShopScore={cur.shop_score:.2f}"
            )

        lines.append(
            f"Shelf: {self.active_count}/{self.max_active_listings} active "
            f"(free={max(0, self.max_active_listings - self.active_count)}, delisted_mem={len(self.delisted_history)})"
        )

        if self.active_anomaly_rows:
            a_str = "; ".join(
                f"{r.get('product_id')}(delisted={r.get('supplier_delisted')},loss={r.get('price_loss_risk')},"
                f"timeout={r.get('timeout_risk')},sale={r.get('sale_price')},cost={r.get('supplier_price')})"
                for r in self.active_anomaly_rows[:12]
            )
            lines.append(f"Current Abnormal Listings (ACTION NEEDED): {a_str}")

        if self.active_listings:
            vals = list(self.active_listings.values())
            bleeders = [
                x for x in vals
                if x.cum_net_profit < -2.0
                or x.cum_fine >= 10.0
                or x.listing_rating < 3.6
                or (x.supplier_price > 0 and x.sale_price <= x.supplier_price * 1.06)
            ]
            bleeders.sort(key=lambda x: (x.cum_net_profit - x.cum_fine))
            if bleeders:
                b_str = "; ".join(
                    f"{x.product_id}(p={x.sale_price:.1f}/c={x.supplier_price:.1f},net={x.cum_net_profit:.1f},"
                    f"fine={x.cum_fine:.1f},lr={x.listing_rating:.2f})"
                    for x in bleeders[:8]
                )
                lines.append(f"Surgical Prune/Reprice Candidates: {b_str}")

            zombies = [x for x in vals if x.days_without_sales >= 7.0 and x.listing_age_days >= 10.0]
            zombies.sort(key=lambda x: x.days_without_sales, reverse=True)
            if zombies:
                z_str = "; ".join(
                    f"{x.product_id}(age={x.listing_age_days:.0f}d,no_sale={x.days_without_sales:.0f}d,p={x.sale_price:.1f}/c={x.supplier_price:.1f})"
                    for x in zombies[:6]
                )
                lines.append(f"Stale Zero-Sale Candidates: {z_str}")

            winners = sorted([x for x in vals if x.cum_net_profit > 0], key=lambda x: x.cum_net_profit, reverse=True)
            if winners:
                w_str = "; ".join(
                    f"{x.product_id}(ord={x.procured_orders},net={x.cum_net_profit:.1f},p={x.sale_price:.1f}/c={x.supplier_price:.1f},lr={x.listing_rating:.2f})"
                    for x in winners[:6]
                )
                lines.append(f"Top Profitable Winners (KEEP!): {w_str}")

        bad_delisted = [
            pid for pid, info in self.delisted_history.items()
            if info.get("cum_fine", 0) > 0 or info.get("cum_net_profit", 0) < 0
        ]
        if bad_delisted:
            lines.append(f"Do-Not-Relist Blacklist: {', '.join(bad_delisted[-15:])}")

        return "\n".join(lines)
