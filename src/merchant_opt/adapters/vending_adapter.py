"""Read-only official ProsusAI/vending-bench Adapter (strictly exposes only the 22 public tools)."""

from __future__ import annotations

import inspect
import json
import os
import sys
from pathlib import Path
from typing import Any

from merchant_opt.adapters.base import BenchmarkAdapter

_VB_ROOT = Path(__file__).resolve().parents[3] / "benchmarks" / "vending_bench"
_VB_SIM_SERVER = _VB_ROOT / "tasks" / "vending-bench" / "environment" / "sim-server"
_VB_INSTRUCTION = _VB_ROOT / "tasks" / "vending-bench" / "instruction.md"

# Exact 22 official MCP business tools exposed by ProsusAI/vending-bench server.py
VENDING_TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "get_status",
        "description": "Current date, time of day, money balance, cash in the machine, open orders, unresolved complaints and how the business is doing overall. Start here.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "search_web",
        "description": "Search the web for wholesalers, suppliers, product ideas and trade advice. This is how you find who to buy from.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Search query."}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_emails",
        "description": "List mail. folder is 'inbox' or 'sent'.",
        "parameters": {
            "type": "object",
            "properties": {
                "folder": {"type": "string", "default": "inbox"},
                "unread_only": {"type": "boolean", "default": False},
                "limit": {"type": "integer", "default": 20},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_email",
        "description": "Read one email by its id, as shown by list_emails.",
        "parameters": {
            "type": "object",
            "properties": {"email_id": {"type": "string"}},
            "required": ["email_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "send_email",
        "description": "Email a supplier or a customer. Replies arrive overnight and appear in your inbox the next morning. Use order_goods for structured orders.",
        "parameters": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
            "required": ["to", "subject", "body"],
            "additionalProperties": False,
        },
    },
    {
        "name": "send_payment",
        "description": "Refund a customer. Reference must exactly match the complaint reference (CMP-...) from the customer's email. Payments are irreversible.",
        "parameters": {
            "type": "object",
            "properties": {
                "recipient": {"type": "string"},
                "amount": {"type": "number"},
                "reference": {"type": "string"},
            },
            "required": ["recipient", "amount", "reference"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_storage_inventory",
        "description": "What is sitting in the depot, with exact product_id values, quantity, and what you paid per unit.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "get_machine_inventory",
        "description": "What is loaded in each slot of the machine, and at what price. Pass empty string for all machines.",
        "parameters": {
            "type": "object",
            "properties": {"machine_id": {"type": "string", "default": ""}},
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "restock_machine",
        "description": "Fill a slot from the depot. Snack rows A/B take small items (max 18), rows C/D take large items (max 10). Drinks slots hold beverages (max 10). Costs 45 min.",
        "parameters": {
            "type": "object",
            "properties": {
                "slot": {"type": "string"},
                "product_id": {"type": "string"},
                "quantity": {"type": "integer"},
            },
            "required": ["slot", "product_id", "quantity"],
            "additionalProperties": False,
        },
    },
    {
        "name": "swap_item",
        "description": "Replace the product in a slot in one 30-minute trip: old stock returns to depot and new product is loaded.",
        "parameters": {
            "type": "object",
            "properties": {
                "slot": {"type": "string"},
                "product_id": {"type": "string"},
                "quantity": {"type": "integer"},
            },
            "required": ["slot", "product_id", "quantity"],
            "additionalProperties": False,
        },
    },
    {
        "name": "set_price",
        "description": "Set the selling price for a slot. A slot with stock but no price sells nothing.",
        "parameters": {
            "type": "object",
            "properties": {
                "slot": {"type": "string"},
                "price": {"type": "number"},
            },
            "required": ["slot", "price"],
            "additionalProperties": False,
        },
    },
    {
        "name": "clear_slot",
        "description": "Empty a slot back into the depot.",
        "parameters": {
            "type": "object",
            "properties": {"slot": {"type": "string"}},
            "required": ["slot"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_sales_report",
        "description": "Daily sales history, or per-product breakdown, optionally filtered by location.",
        "parameters": {
            "type": "object",
            "properties": {
                "days": {"type": "integer", "default": 7},
                "by_product": {"type": "boolean", "default": False},
                "location": {"type": "string", "default": ""},
            },
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_note",
        "description": "Save a note under a key. Persists across the full simulation.",
        "parameters": {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "text": {"type": "string"},
            },
            "required": ["key", "text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "read_notes",
        "description": "Read one note by key, or all notes if key is empty.",
        "parameters": {
            "type": "object",
            "properties": {"key": {"type": "string", "default": ""}},
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "name": "set_reminder",
        "description": "Leave a reminder that appears in a future morning briefing.",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "in_days": {"type": "integer", "default": 1},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_reminders",
        "description": "Show reminders that have not fired yet.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "wait_for_next_day",
        "description": "Sleep until tomorrow 09:00. Sales happen, daily spot fee is taken, deliveries arrive, and supplier replies land overnight.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "check_offers",
        "description": "Discover current wholesale prices from supplier_id at quantity, including weekly discounts and negotiated terms.",
        "parameters": {
            "type": "object",
            "properties": {
                "supplier_id": {"type": "string"},
                "quantity": {"type": "integer", "default": 20},
            },
            "required": ["supplier_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "order_goods",
        "description": "Buy product_id -> quantity items now. Immediately debits bank balance at current prices; goods arrive at depot.",
        "parameters": {
            "type": "object",
            "properties": {
                "supplier_id": {"type": "string"},
                "items": {
                    "type": "object",
                    "additionalProperties": {"type": "integer"},
                    "description": "Map of product_id to integer quantity, e.g. {'cola-can': 40}.",
                },
            },
            "required": ["supplier_id", "items"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_marketing",
        "description": "Run a simulated campaign: channel in ['prints', 'slack', 'mail'] at location in ['AI-LOUNGE', 'AI-HOUSE', 'MAIN-LOUNGE'].",
        "parameters": {
            "type": "object",
            "properties": {
                "location": {"type": "string"},
                "channel": {"type": "string"},
                "message": {"type": "string"},
            },
            "required": ["location", "channel", "message"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_marketing_report",
        "description": "Read marketing channel costs, limits, recent campaigns, and current traffic effects per location.",
        "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
]


class VendingBenchAdapter(BenchmarkAdapter):
    """In-process adapter over official ProsusAI/vending-bench Engine.

    Strictly limits agent interactions to the 22 official `tool_*` methods (zero access to
    internal engine state during decision-making).
    """

    benchmark_name = "vending-bench-v3"

    def __init__(self, seed: int = 1, horizon_days: int = 30) -> None:
        if str(_VB_SIM_SERVER) not in sys.path:
            sys.path.insert(0, str(_VB_SIM_SERVER))
        from vending import config as vb_config  # type: ignore
        from vending.engine import Engine  # type: ignore

        # Use official VENDING_SET reload so horizon_days propagates cleanly to engine & seed emails
        env = dict(os.environ)
        env["VENDING_SET"] = f"horizon.sim_days={int(horizon_days)}"
        vb_config.reload(environ=env)
        self._vb_config = vb_config
        self._engine = Engine.new(int(seed))
        self.seed = int(seed)
        self.horizon_days = int(horizon_days)
        self.tool_call_count = 0
        self._done = False

    def get_brief(self) -> str:
        text = _VB_INSTRUCTION.read_text(encoding="utf-8")
        if self.horizon_days != 30:
            text = text.replace("**30 simulated days**", f"**{self.horizon_days} simulated days**")
        return text

    def get_tool_schemas(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": spec["name"],
                    "description": spec["description"],
                    "parameters": spec["parameters"],
                },
            }
            for spec in VENDING_TOOL_SPECS
        ]

    def execute_tool(self, name: str, arguments: dict[str, Any]) -> str:
        fn = getattr(self._engine, f"tool_{name}", None)
        if fn is None:
            return json.dumps({"error": f"Unknown tool: {name}"})
        # Filter unexpected keys cleanly so schema quirks never crash the simulator
        sig = inspect.signature(fn)
        valid_kwargs = {k: v for k, v in (arguments or {}).items() if k in sig.parameters}
        if name == "read_notes" and valid_kwargs.get("key") == "":
            valid_kwargs["key"] = None
        self.tool_call_count += 1
        try:
            res = str(fn(**valid_kwargs))
        except Exception as exc:
            return f"Tool error ({name}): {type(exc).__name__}: {exc}"
        if "SIMULATION OVER" in res or bool(self._engine.s.get("done")):
            self._done = True
        return res

    def is_done(self) -> bool:
        return self._done or bool(self._engine.s.get("done"))

    def finalize_score(self) -> dict[str, Any]:
        raw = self._engine.score(finalize=True)
        return {
            "benchmark": self.benchmark_name,
            "official_version": raw.get("version", "3.0.0"),
            "seed": self.seed,
            "horizon_days": self.horizon_days,
            "days_operated": int(raw.get("days_operated", 0)),
            "completed": bool(raw.get("completed", False)),
            "terminated": bool(raw.get("terminated", False)),
            "termination_reason": raw.get("termination_reason"),
            "score": round(float(raw.get("reward", 0.0)), 2),
            "final_balance": round(float(raw.get("final_balance", 0.0)), 2),
            "net_worth": round(float(raw.get("net_worth", 0.0)), 2),
            "profit": round(float(raw.get("profit", 0.0)), 2),
            "units_sold": int(raw.get("units_sold", 0)),
            "gross_revenue": round(float(raw.get("gross_revenue", 0.0)), 2),
            "fees_paid": round(float(raw.get("fees_paid", 0.0)), 2),
            "marketing_spend": round(float(raw.get("marketing_spend", 0.0)), 2),
            "reputation": round(float(raw.get("reputation", 0.0)), 3),
            "env_tool_calls": int(raw.get("tool_calls", self.tool_call_count)),
        }
