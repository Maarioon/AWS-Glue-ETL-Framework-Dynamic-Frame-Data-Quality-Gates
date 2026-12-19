"""Row-level quarantine plus a failure-tolerance gate."""
from __future__ import annotations

from .rules import column_values, is_complete, uniqueness

ROW_RULES = {
    "account_id complete": lambda r: r.get("account_id") not in (None, ""),
    "amount > 0": lambda r: isinstance(r.get("amount"), (int, float)) and r["amount"] > 0,
}


def split(rows: list[dict]):
    good, bad, failures = [], [], {k: 0 for k in ROW_RULES}
    seen = set()
    for r in rows:
        failed = [name for name, f in ROW_RULES.items() if not f(r)]
        if r.get("transaction_id") in seen:
            failed.append("transaction_id unique")
        seen.add(r.get("transaction_id"))
        for name in failed:
            failures[name] = failures.get(name, 0) + 1
        (bad if failed else good).append({"row": r, "failed": failed} if failed else r)
    return good, bad, failures


def run(rows: list[dict], tolerance: float = 0.01) -> dict:
    good, bad, failures = split(rows)
    share = len(bad) / len(rows) if rows else 0.0
    return {"good": good, "quarantine": bad, "failure_share": share, "failures": failures, "halt": share > tolerance}
