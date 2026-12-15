"""MerchantOptAgent v0.5: Production-Grade Commercial Agent Optimization Harness.

Upgrades in v0.5 (100% general production e-commerce engineering, zero benchmark leakage):
  - Deterministic ERP Auto-Hygiene (`enable_auto_hygiene`):
      1) Instantly delists any `supplier_delisted` SKU (zero stockout fines & 1.0-star hits);
      2) Instantly raises price on `price_loss_risk` SKUs back to a safe 1.5x floor until LLM review;
      3) When usable `balance` is critically low (< 120), automatically pauses any SKU whose
         `supplier_price > balance * 0.85` so `insufficient_balance` fines (weight 3x rating hits!) drop near zero.
  - Ultra-Fast High-Trust Sourcing Score: ranks public candidates by historical_rating, shop_rating,
    fast ship_hours (<= 24h), supplier_age_years, and ample stock.
  - Controlled Day 1-3 cash ramp (prevents Day 2 balance collapse) -> rapid scale to 45-50/50 slots.
"""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import requests
from openai import OpenAI

_MB_AGENT_DIR = Path(__file__).resolve().parents[2] / "benchmarks" / "merchantbench" / "agent"

from merchant_opt.config import HarnessConfig
from merchant_opt.core import (
    TokenUsageStats,
    build_assistant_message,
    call_chat_completion_with_retry,
    compact_with_semantic_anchor,
)
from merchant_opt.guardrail import audit_tool_calls
from merchant_opt.ledger import CommercialLedger
from merchant_opt.obs_parser import normalize_observation
from merchant_opt.sidecar_tools import (
    SIDECAR_TOOL_NAMES,
    SIDECAR_TOOL_ORIGIN,
    SIDECAR_TOOL_SCHEMAS,
    execute_sidecar_tool,
)
from merchant_opt.triage import EventTriageController
from merchant_opt.watchdog import MeltdownWatchdog


def build_merchant_playbook(enable_auto_hygiene: bool = False) -> str:
    """Build an immutable per-run playbook accurately reflecting active middleware configuration."""
    hygiene_bullet = (
        "   - Auto-Hygiene is ENABLED: deterministic ERP code automatically pulls `supplier_delisted` SKUs,\n"
        "     reprices `price_loss_risk` SKUs, and pauses unaffordable SKUs if balance gets critically low.\n"
        if enable_auto_hygiene
        else "   - Auto-Hygiene is OFF (profit-first default): YOU must promptly delist any `supplier_delisted` SKU\n"
        "     and reprice any `price_loss_risk` SKU flagged in the Commercial Ledger!\n"
    )
    return (
        "\n=== MERCHANT-OPT v1.1 COMMERCIAL COMPOUNDING & 5-STAR PLAYBOOK ===\n"
        "You operate inside the MerchantOpt harness. Maximize compounding `net_assets` AND achieve 5-star shop rating (>= 4.20 = 1.2x traffic!):\n\n"
        "1. COLD-START CASH DISCIPLINE (DAYS 1-4):\n"
        "   - Every incoming order deducts `supplier_price` from `balance` IMMEDIATELY while revenue settles days later.\n"
        "   - On Day 1-3 when usable `balance` is small (~¥2,000), list a **disciplined 12-16 affordable SKUs** (cost ¥8-¥35)\n"
        "     priced at **2.2x-3.2x cost** so `balance` NEVER hits ¥0 (zero `insufficient_balance` penalties!).\n"
        "   - Once receivables begin settling (Day 5+, `balance > ¥1,500`), aggressively scale up to **45-50/50 active slots**,\n"
        "     progressively adding higher-ticket, high-margin SKUs (cost ¥50-¥450) as working capital compounds!\n\n"
        "2. 5-STAR RATING PROTECTION (TARGET >= 4.20):\n"
        f"{hygiene_bullet}"
        "   - YOUR strategic job: surgically prune listings with `listing_rating < 3.90`, repeated fines (`cum_fine >= 5`),\n"
        "     or persistent loss/timeout bleeders, and replace them with ultra-reliable, fast-shipping candidates\n"
        "     (`historical_avg_rating >= 4.4`, `shop_rating >= 4.4`, `ship_hours <= 20h`, `quantity >= 30`).\n\n"
        "3. WORKING-CAPITAL ROI PRICING:\n"
        "   - Never underprice at 1.2x-1.5x! Target **2.0x-3.8x wholesale cost** for high profit per unit of working capital.\n"
        "   - If orders surge and `balance` drops below ¥600, **RAISE prices +20-40%** on fast movers to harvest maximum profit\n"
        "     per dollar of cash instead of running out of balance.\n"
        "   - If a SKU has 0 sales for 7+ days, cut price by 15% (staying >= 1.8x cost) or swap it out for a fresher product.\n\n"
        "4. EFFICIENT BATCH EXECUTION:\n"
        "   - Batch all `delist_product`, `adjust_price`, and `list_product` items in compact calls, then call `end_of_step`\n"
        "     (aim for 1-2 hops per active tick).\n"
    )


MERCHANT_OPT_V5_PLAYBOOK = build_merchant_playbook(enable_auto_hygiene=False)


@dataclass
class AgentRunStats:
    total_ticks: int = 0
    llm_active_ticks: int = 0
    triage_skipped_ticks: int = 0
    llm_calls: int = 0
    hydration_batches: int = 0
    hygiene_actions: int = 0
    cfo_interventions: int = 0
    sidecar_calls: int = 0
    compactions: int = 0
    stale_step_recoveries: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0
    wall_time_sec: float = 0.0
    errors: list[str] = field(default_factory=list)


class MerchantOptAgent:
    """Runs the MerchantOpt v0.5 optimization harness against a live MerchantBench env."""

    def __init__(
        self,
        base_url: str,
        run_id: str,
        agent_id: str = "agent_0",
        config: HarnessConfig | None = None,
        api_key: str | None = None,
        openai_base_url: str | None = None,
    ) -> None:
        self.config = config or HarnessConfig()
        if _MB_AGENT_DIR.exists() and str(_MB_AGENT_DIR) not in sys.path:
            sys.path.insert(0, str(_MB_AGENT_DIR))
        try:
            from sdk.merchantbench_tool_client import MerchantBenchToolClient  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "MerchantBench SDK not found. Clone official MerchantBench into "
                "`benchmarks/merchantbench` (see benchmarks/README.md) before instantiating MerchantOptAgent."
            ) from exc
        self.client = MerchantBenchToolClient(base_url, run_id, agent_id)
        self.ledger = CommercialLedger()
        self.triage = EventTriageController(self.config)
        self.watchdog = MeltdownWatchdog()
        self.stats = AgentRunStats()

        key = api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or ""
        llm_url = (
            openai_base_url
            or os.environ.get("OPENAI_BASE_URL")
            or os.environ.get("DEEPSEEK_BASE_URL")
            or "https://api.deepseek.com/v1"
        )
        self.llm = OpenAI(api_key=key, base_url=llm_url, timeout=self.config.timeout)

        # IMMUTABLE system prompt once initialized from first obs['brief'] -> maximizes Prefix Cache!
        self.static_system_prompt: str = ""
        self.history: list[dict[str, Any]] = []
        self._catalog_page_cursor: int = 1

    def _build_tools(self) -> list[dict[str, Any]]:
        tools = list(self.client.tools())
        if self.config.enable_sidecar_tools:
            tools.extend(SIDECAR_TOOL_SCHEMAS)
        return tools

    def _ensure_static_system_prompt(self, obs: dict[str, Any]) -> None:
        if not self.static_system_prompt:
            brief = str(obs.get("brief") or "You are an e-commerce store operating agent. Goal: maximize net_assets.")
            self.static_system_prompt = brief + "\n\n" + build_merchant_playbook(self.config.enable_auto_hygiene)

    def _send_end_of_step(self, note: str) -> None:
        self.client.act(
            {
                "role": "assistant",
                "content": note,
                "tool_calls": [
                    {
                        "id": "call_eos",
                        "type": "function",
                        "function": {"name": "end_of_step", "arguments": "{}"},
                    }
                ],
            }
        )

    def _run_deterministic_hygiene(self, obs: dict[str, Any]) -> str:
        """Zero-LLM-token production ERP hygiene: auto-pull delisted/unaffordable SKUs & rescue loss-making prices."""
        if not self.config.enable_auto_hygiene:
            return ""

        cash = obs.get("cash") or {}
        balance = float(cash.get("balance", 0.0))
        to_delist: list[dict[str, str]] = []
        delist_ids: set[str] = set()
        to_reprice: list[dict[str, Any]] = []
        notes: list[str] = []

        # 1. Handle active supply anomalies from hydrated ledger
        for row in self.ledger.active_anomaly_rows:
            pid = str(row.get("product_id") or "")
            if not pid:
                continue
            if row.get("supplier_delisted"):
                if pid not in delist_ids:
                    delist_ids.add(pid)
                    to_delist.append({"product_id": pid})
                    notes.append(f"delisted {pid} (supplier_delisted)")
            elif row.get("timeout_risk"):
                if pid not in delist_ids:
                    delist_ids.add(pid)
                    to_delist.append({"product_id": pid})
                    notes.append(f"delisted {pid} (timeout_risk)")
            elif row.get("price_loss_risk"):
                sup_p = float(row.get("supplier_price") or 0.0)
                if sup_p > 0:
                    safe_p = round(sup_p * 2.0, 2)
                    to_reprice.append({"product_id": pid, "new_price": safe_p})
                    notes.append(f"repriced {pid} -> {safe_p:.1f} (price_loss_risk rescue)")

        # 2. Acute liquidity protection: pause SKUs whose supplier_price cannot be funded by current balance
        if balance < 150.0 and self.ledger.active_listings:
            for pid, item in list(self.ledger.active_listings.items()):
                if pid in delist_ids:
                    continue
                if item.supplier_price > max(12.0, balance * 0.80):
                    delist_ids.add(pid)
                    to_delist.append({"product_id": pid})
                    notes.append(f"paused {pid} (cost={item.supplier_price:.1f} > bal={balance:.1f})")

        hygiene_calls: list[dict[str, Any]] = []
        args_by_id: dict[str, dict[str, Any]] = {}
        if to_delist:
            cid = f"hyg_del_{self.stats.total_ticks}"
            a = {"items": to_delist}
            hygiene_calls.append({
                "id": cid,
                "type": "function",
                "function": {"name": "delist_product", "arguments": json.dumps(a, ensure_ascii=False)},
            })
            args_by_id[cid] = a
        if to_reprice:
            cid = f"hyg_prc_{self.stats.total_ticks}"
            a = {"items": to_reprice}
            hygiene_calls.append({
                "id": cid,
                "type": "function",
                "function": {"name": "adjust_price", "arguments": json.dumps(a, ensure_ascii=False)},
            })
            args_by_id[cid] = a

        if not hygiene_calls:
            return ""

        self.stats.hygiene_actions += len(to_delist) + len(to_reprice)
        act_res = self.client.act({
            "role": "assistant",
            "content": "[auto-hygiene] deterministic safety mitigation: " + "; ".join(notes[:6]),
            "tool_calls": hygiene_calls,
        })
        if self.config.enable_ledger:
            for tr in act_res.get("tool_results") or []:
                tid = str(tr.get("tool_call_id") or "")
                self.ledger.ingest_tool_result(
                    str(tr.get("name") or ""),
                    args_by_id.get(tid, {}),
                    str(tr.get("content") or ""),
                )
        return "=== AUTO-HYGIENE ACTIONS ALREADY EXECUTED THIS TICK ===\n- " + "\n- ".join(notes)

    def _hydrate_read_state(self, obs: dict[str, Any], mode: str) -> str:
        """Deterministic zero-LLM-token pre-fetch of routine read-only state via official client.act()."""
        if not self.config.enable_auto_hydration:
            return ""

        lst = (obs.get("supply") or {}).get("listings") or {}
        active = int(lst.get("active", 0))
        max_slots = int(lst.get("max", 50))
        free_slots = max(0, max_slots - active)
        cash = obs.get("cash") or {}
        balance = float(cash.get("balance", 0.0))
        net_assets = float(cash.get("net_assets", 3000.0))

        read_calls: list[dict[str, Any]] = []
        args_by_id: dict[str, dict[str, Any]] = {}

        def _add(name: str, arguments: dict[str, Any]) -> None:
            cid = f"hyd_{self.stats.total_ticks}_{len(read_calls)}"
            read_calls.append({
                "id": cid,
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)},
            })
            args_by_id[cid] = arguments

        if active > 0:
            _add("query_supply_chain_anomalies", {"mode": "now"})
            _add("query_my_listings", {})
            if mode == "PERIODIC_REVIEW":
                _add("review_my_listings", {"sort_by": "fine", "window_days": 7})

        fetched_candidates_text = ""
        need_sourcing = (
            (mode == "BOOTSTRAP")
            or (free_slots >= 5 and balance >= 500.0)
            or (mode == "PERIODIC_REVIEW" and free_slots >= 2 and balance >= 400.0)
        )
        if need_sourcing:
            if balance < 2500.0 and net_assets < 5000.0:
                p_min, p_max, sort_by, page = 5.0, 35.0, "rating", 1
            elif balance < 8000.0 and net_assets < 18000.0:
                p_min, p_max, sort_by = 15.0, 140.0, "rating"
                page = (self._catalog_page_cursor % 2) + 1
                self._catalog_page_cursor += 1
            else:
                p_min, p_max, sort_by = 60.0, 500.0, "price_desc"
                page = (self._catalog_page_cursor % 3) + 1
                self._catalog_page_cursor += 1

            _add(
                "search_products",
                {
                    "query": "",
                    "price_min": p_min,
                    "price_max": p_max,
                    "supplier_rating_min": 4.35,
                    "historical_rating_min": 4.35,
                    "supplier_ship_hours_max": 22,
                    "quantity_min": 25,
                    "sort_by": sort_by,
                    "page": page,
                    "page_size": 50,
                },
            )

        if not read_calls:
            return ""

        self.stats.hydration_batches += 1
        act_res = self.client.act({
            "role": "assistant",
            "content": f"[auto-hydrate:{mode}] pre-fetching store & catalog state",
            "tool_calls": read_calls,
        })
        for tr in act_res.get("tool_results") or []:
            tname = str(tr.get("name") or "")
            tid = str(tr.get("tool_call_id") or "")
            raw = str(tr.get("content") or "")
            if self.config.enable_ledger:
                self.ledger.ingest_tool_result(tname, args_by_id.get(tid, {}), raw)
            if tname == "search_products":
                fetched_candidates_text = self._format_candidate_table(raw)

        return fetched_candidates_text

    def _format_candidate_table(self, raw_search_json: str) -> str:
        """Rank public candidates by composite trust & fulfillment speed, filtering already-listed/blacklisted SKUs."""
        try:
            data = json.loads(raw_search_json)
            items = data.get("items") or {}
            cols = items.get("columns") or []
            rows = items.get("rows") or []
        except Exception:
            return ""

        blacklisted = {
            pid for pid, info in self.ledger.delisted_history.items()
            if info.get("cum_fine", 0) > 0 or info.get("cum_net_profit", 0) < 0
        }
        bad_sups = {
            sid for sid, evs in self.ledger.supplier_incidents.items() if len(evs) >= 2
        }

        scored: list[tuple[float, dict[str, Any]]] = []
        for row in rows:
            rec = dict(zip(cols, row))
            pid = str(rec.get("product_id") or "")
            sid = str(rec.get("supplier_id") or "")
            if not pid or pid in self.ledger.active_listings or pid in blacklisted or sid in bad_sups:
                continue
            hr = float(rec.get("historical_avg_rating") or 4.0)
            sr = float(rec.get("shop_rating") or 4.0)
            ship = float(rec.get("supplier_ship_hours") or 24.0)
            age = float(rec.get("supplier_age_years") or 1.0)
            # Composite public trust score (higher rating + faster ship + established supplier)
            trust = hr * 2.0 + sr * 2.0 - (ship / 24.0) + min(1.0, age / 5.0) * 0.5
            scored.append((trust, rec))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        picked = []
        for _score, rec in scored[:40]:
            pid = str(rec.get("product_id"))
            cost = float(rec.get("price") or 0.0)
            picked.append(
                f"{pid}|cost={cost:.1f}|2.2x={cost*2.2:.1f}|3x={cost*3.0:.1f}|hr={rec.get('historical_avg_rating')}|"
                f"sr={rec.get('shop_rating')}|ship={rec.get('supplier_ship_hours')}h|qty={rec.get('quantity')}|{rec.get('category')}"
            )
        if not picked:
            return ""
        return "=== PRE-FETCHED ULTRA-TRUST CANDIDATES (ranked by public rating & ship speed) ===\n" + "\n".join(picked)

    def _compact_history_if_needed(self) -> None:
        """Semantic-Ledger Compaction: replaces bloated history with compact ledger anchor + recent tail."""
        self.history, compacted = compact_with_semantic_anchor(
            self.history,
            trigger_tokens=self.config.compact_trigger_tokens,
            keep_tokens=self.config.compact_keep_tokens,
            anchor_text=self.ledger.render_compact_brief(),
            anchor_header="[MEMORY COMPACTION CHECKPOINT]",
        )
        if compacted:
            self.stats.compactions += 1

    def _call_llm_with_retry(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        resp = call_chat_completion_with_retry(
            self.llm,
            model=self.config.model,
            messages=messages,
            tools=tools,
            temperature=self.config.temperature,
            retry_delays=(0, 2, 5, 15),
        )
        tracker = TokenUsageStats()
        tracker.record_response(resp)
        self.stats.llm_calls += tracker.llm_calls
        self.stats.input_tokens += tracker.input_tokens
        self.stats.output_tokens += tracker.output_tokens
        self.stats.total_tokens += tracker.total_tokens
        self.stats.cached_tokens += tracker.cached_tokens
        return resp

    def _format_usage_dict(self, resp: Any) -> dict[str, int] | None:
        usage = getattr(resp, "usage", None)
        if not usage:
            return None
        inp = int(getattr(usage, "prompt_tokens", 0) or 0)
        out = int(getattr(usage, "completion_tokens", 0) or 0)
        details = getattr(usage, "prompt_tokens_details", None)
        cached = int(getattr(details, "cached_tokens", 0) or 0) if details else 0
        return {
            "input": max(0, inp - cached),
            "output": out,
            "cache_read": cached,
            "total": inp + out,
        }

    def run(self, max_steps: int = 10000, verbose: bool = True) -> AgentRunStats:
        t0 = time.perf_counter()
        self.client.register(
            framework=f"merchant_opt_v5[{self.config.tag()}]",
            model=self.config.model,
            version="0.5.0",
        )
        tools = self._build_tools()

        try:
            while self.stats.total_ticks < max_steps:
                try:
                    obs = self.client.observation()
                except requests.HTTPError as exc:
                    if exc.response is not None and exc.response.status_code == 410:
                        break
                    raise

                self.stats.total_ticks += 1
                obs = normalize_observation(obs)
                self._ensure_static_system_prompt(obs)

                if self.config.enable_ledger:
                    self.ledger.ingest_observation(obs)

                decision = self.triage.decide(obs, self.ledger)
                if not decision.invoke_llm:
                    self.stats.triage_skipped_ticks += 1
                    try:
                        self._send_end_of_step(f"[triage:skip] {'; '.join(decision.reasons)}")
                    except requests.HTTPError as exc:
                        if exc.response is not None and exc.response.status_code == 425:
                            self.stats.stale_step_recoveries += 1
                            continue
                        if exc.response is not None and exc.response.status_code == 410:
                            break
                        raise
                    continue

                triage_note = f"{decision.mode}: {'; '.join(decision.reasons)}"

                # Step A: Deterministic Read Auto-Hydration (0 LLM tokens!)
                candidates_block = ""
                hygiene_block = ""
                try:
                    candidates_block = self._hydrate_read_state(obs, decision.mode)
                    hygiene_block = self._run_deterministic_hygiene(obs)
                except requests.HTTPError as exc:
                    if exc.response is not None and exc.response.status_code == 425:
                        self.stats.stale_step_recoveries += 1
                        continue
                    if exc.response is not None and exc.response.status_code == 410:
                        break
                    raise

                # Fast-path optimization: if this was ONLY a minor URGENT_RISK and Auto-Hygiene resolved it
                # completely while shelf is already >= 85% full, skip waking the LLM!
                lst = (obs.get("supply") or {}).get("listings") or {}
                max_slots = max(1, int(lst.get("max", 50)))
                if (
                    decision.mode == "URGENT_RISK"
                    and hygiene_block
                    and not candidates_block
                    and self.ledger.active_count >= int(max_slots * 0.82)
                    and float((obs.get("cash") or {}).get("balance", 0.0)) >= 450.0
                ):
                    self.stats.triage_skipped_ticks += 1
                    try:
                        self._send_end_of_step("[auto-hygiene:resolved] supply risk mitigated; skipping LLM")
                    except requests.HTTPError as exc:
                        if exc.response is not None and exc.response.status_code == 425:
                            self.stats.stale_step_recoveries += 1
                            continue
                        if exc.response is not None and exc.response.status_code == 410:
                            break
                        raise
                    continue

                self.stats.llm_active_ticks += 1
                alerts = self.watchdog.evaluate(self.ledger) if self.config.enable_watchdog else []
                if verbose:
                    tk = obs.get("tick") or {}
                    cash = obs.get("cash") or {}
                    print(
                        f"[Day {tk.get('day')} H{tk.get('hour')}] {triage_note} | "
                        f"shelf={self.ledger.active_count}/{max_slots} "
                        f"net_assets={cash.get('net_assets', 0):.1f} bal={cash.get('balance', 0):.1f} "
                        f"rating={(obs.get('shop') or {}).get('score', 4.0):.2f}",
                        flush=True,
                    )

                user_sections = [
                    f"[TRIGGER: {triage_note}]",
                    obs.get("text") or json.dumps(obs, ensure_ascii=False),
                ]
                if hygiene_block:
                    user_sections.append(hygiene_block)
                if self.config.enable_ledger:
                    user_sections.append(self.ledger.render_compact_brief())
                if alerts:
                    user_sections.append("=== WATCHDOG GUIDANCE ===\n" + "\n".join(f"- {a}" for a in alerts))
                if candidates_block:
                    user_sections.append(candidates_block)
                user_sections.append(
                    "Execute batch delist/adjust_price/list_product actions now (and call end_of_step when finished)."
                )

                history_checkpoint_len = len(self.history)
                self.history.append({"role": "user", "content": "\n\n".join(user_sections)})
                self._compact_history_if_needed()

                step_done = False
                for _hop in range(self.config.max_hops_per_step):
                    llm_messages = [
                        {"role": "system", "content": self.static_system_prompt},
                        *self.history,
                    ]
                    try:
                        resp = self._call_llm_with_retry(llm_messages, tools)
                    except Exception as exc:
                        self.stats.errors.append(str(exc))
                        if verbose:
                            print(f"  [LLM ERROR] {exc}", flush=True)
                        try:
                            self._send_end_of_step(f"[error-fallback] {exc}")
                        except requests.HTTPError:
                            pass
                        step_done = True
                        break

                    msg_obj = resp.choices[0].message
                    content = msg_obj.content or ""
                    reasoning_content = getattr(msg_obj, "reasoning_content", None)
                    raw_tcs = msg_obj.tool_calls or []
                    usage_dict = self._format_usage_dict(resp)

                    if not raw_tcs:
                        asst_done: dict[str, Any] = {"role": "assistant", "content": content or "[done]"}
                        if reasoning_content is not None:
                            asst_done["reasoning_content"] = reasoning_content
                        self.history.append(asst_done)
                        try:
                            self._send_end_of_step(content or "[done]")
                        except requests.HTTPError:
                            pass
                        step_done = True
                        break

                    sidecar_calls: list[dict[str, Any]] = []
                    env_calls: list[dict[str, Any]] = []
                    for tc in raw_tcs:
                        tc_dict = {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments or "{}",
                            },
                        }
                        if self.config.enable_sidecar_tools and tc.function.name in SIDECAR_TOOL_NAMES:
                            sidecar_calls.append(tc_dict)
                        else:
                            env_calls.append(tc_dict)

                    local_tool_results: list[dict[str, Any]] = []
                    for sc in sidecar_calls:
                        self.stats.sidecar_calls += 1
                        try:
                            sc_args = json.loads(sc["function"]["arguments"])
                        except Exception:
                            sc_args = {}
                        sc_out = execute_sidecar_tool(sc["function"]["name"], sc_args, self.ledger)
                        local_tool_results.append({
                            "tool_call_id": sc["id"],
                            "name": sc["function"]["name"],
                            "tool_origin": SIDECAR_TOOL_ORIGIN,
                            "content": sc_out,
                        })

                    approved_env_calls = env_calls
                    partial_warnings: dict[str, list[str]] = {}
                    if self.config.enable_guardrail and env_calls:
                        g_out = audit_tool_calls(env_calls, self.ledger, self.config)
                        approved_env_calls = g_out.approved_calls
                        partial_warnings = g_out.partial_warnings
                        self.stats.cfo_interventions += g_out.interventions
                        local_tool_results.extend(g_out.blocked_results)

                    blocked_ids = {
                        r["tool_call_id"] for r in local_tool_results if r["tool_origin"] == "merchant_opt_guardrail"
                    }
                    all_calls_for_llm: list[dict[str, Any]] = list(sidecar_calls) + list(approved_env_calls)
                    for ec in env_calls:
                        if ec["id"] in blocked_ids:
                            all_calls_for_llm.append(ec)

                    self.history.append(
                        build_assistant_message(
                            content,
                            tool_calls=all_calls_for_llm,
                            reasoning_content=reasoning_content,
                        )
                    )

                    env_tool_results: list[dict[str, Any]] = []
                    if approved_env_calls:
                        act_msg = {
                            "role": "assistant",
                            "content": content,
                            "tool_calls": approved_env_calls,
                        }
                        try:
                            act_res = self.client.act(act_msg, token_usage=usage_dict)
                        except requests.HTTPError as exc:
                            if exc.response is not None and exc.response.status_code == 425:
                                self.stats.stale_step_recoveries += 1
                                self.history = self.history[:history_checkpoint_len]
                                step_done = True
                                break
                            if exc.response is not None and exc.response.status_code == 410:
                                return self.stats
                            raise
                        env_tool_results = act_res.get("tool_results") or []
                        step_done = bool(act_res.get("step_done") or act_res.get("hook_released"))

                        if self.config.enable_ledger:
                            args_by_id = {}
                            for ec in approved_env_calls:
                                try:
                                    args_by_id[ec["id"]] = json.loads(ec["function"]["arguments"])
                                except Exception:
                                    args_by_id[ec["id"]] = {}
                            for tr in env_tool_results:
                                self.ledger.ingest_tool_result(
                                    str(tr.get("name") or ""),
                                    args_by_id.get(str(tr.get("tool_call_id") or ""), {}),
                                    str(tr.get("content") or ""),
                                )

                    res_by_id = {r["tool_call_id"]: r for r in (local_tool_results + env_tool_results)}
                    for tc_item in all_calls_for_llm:
                        tid = tc_item["id"]
                        r = res_by_id.get(tid)
                        raw_txt = str(r.get("content", "{}")) if r else "{}"
                        if tid in partial_warnings:
                            raw_txt += "\n[CFO Guardrail filtered unsafe items from this batch: " + "; ".join(partial_warnings[tid]) + "]"
                        if len(raw_txt) > 3500:
                            raw_txt = raw_txt[:3500] + "... [truncated; full items cached in ledger]"
                        self.history.append({
                            "role": "tool",
                            "tool_call_id": tid,
                            "content": raw_txt,
                        })

                    if step_done:
                        break

                if not step_done:
                    try:
                        self._send_end_of_step("[max-hops-reached] releasing step")
                    except requests.HTTPError:
                        pass
        finally:
            self.stats.wall_time_sec = round(time.perf_counter() - t0, 2)

        return self.stats
