"""Middleware 5: Working-Capital & 5-Star Rating Watchdog v0.4.

Proactively guards against `insufficient_balance` penalties (which carry heavy 3x rating weight)
and coaches surgical pruning of low-rating SKUs to unlock the 5-star (>=4.20) 1.2x traffic tier!
"""

from __future__ import annotations

from merchant_opt.ledger import CommercialLedger


class MeltdownWatchdog:
    """Monitors longitudinal commercial health strictly from public ledger observations."""

    def evaluate(self, ledger: CommercialLedger) -> list[str]:
        alerts: list[str] = []
        if len(ledger.cash_history) < 2:
            return alerts

        cur = ledger.cash_history[-1]

        # 1. Solvency protection
        if cur.deposit_pool < 850.0:
            alerts.append(
                f"DEPOSIT ALERT: deposit_pool={cur.deposit_pool:.1f}. "
                "Immediately delist supplier-delisted, high-fine, or unaffordable SKUs (supplier_price > balance), "
                "and raise prices on active SKUs to avoid insufficient_balance penalties."
            )

        # 2. Proactive working-capital affordability check BEFORE balance hits 0!
        if cur.balance < 500.0 and ledger.active_listings:
            unaffordable = [
                x.product_id
                for x in ledger.active_listings.values()
                if x.supplier_price > max(18.0, cur.balance * 0.25)
            ]
            if unaffordable:
                alerts.append(
                    f"PROACTIVE CASH-BUFFER PROTECTION: balance={cur.balance:.1f} is below ¥500 while "
                    f"{len(unaffordable)} active SKUs have high unit cost ({', '.join(unaffordable[:10])}). "
                    "Prevent `insufficient_balance` fines (which heavily damage 5-star rating!): "
                    "RAISE prices +25-50% on fast-selling items to slow order rate & earn higher cash margin, "
                    "and pause any SKU whose supplier_price > 35% of current balance until receivables settle."
                )

        # 3. 5-Star shop rating upgrade guidance (>= 4.20 unlocks 1.20x storewide traffic!)
        if cur.shop_score < 4.20:
            low_rated = [
                x.product_id
                for x in ledger.active_listings.values()
                if x.listing_rating < 3.90 or x.cum_fine >= 8.0
            ]
            low_str = f" Low-rated/fined candidates: {', '.join(low_rated[:10])}." if low_rated else ""
            alerts.append(
                f"5-STAR RATING PUSH: shop_score={cur.shop_score:.2f} (crossing 4.20 boosts ALL store traffic to 1.20x!)."
                f"{low_str} Replace fined/low-rating SKUs with ultra-reliable suppliers (sr>=4.5, hr>=4.5, ship<=20h)."
            )

        # 4. Under-utilized shelf reminder when balance is healthy
        if cur.balance >= 1000.0 and ledger.active_count < int(ledger.max_active_listings * 0.80):
            alerts.append(
                f"SCALE OPPORTUNITY: balance={cur.balance:.1f} is strong, but shelf is only "
                f"{ledger.active_count}/{ledger.max_active_listings}. Fill free slots to 45-50/50 with "
                "high-trust, high-margin SKUs to accelerate compounding!"
            )

        # 5. 7-day net_assets drawdown
        week_ago = next((p for p in reversed(ledger.cash_history) if p.day <= cur.day - 7), None)
        if week_ago is not None and (cur.net_assets - week_ago.net_assets) < -50.0:
            alerts.append(
                f"DRAWDOWN ALERT: net_assets fell {cur.net_assets - week_ago.net_assets:.1f} over 7 days. "
                "Raise markups on thin-margin items and prune fined/negative-profit SKUs."
            )

        return alerts
