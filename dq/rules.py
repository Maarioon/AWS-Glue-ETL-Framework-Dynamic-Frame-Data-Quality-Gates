"""Data quality rules mirroring AWS Glue Data Quality semantics."""
from __future__ import annotations


def is_complete(rows: list[dict], col: str) -> float:
    return sum(1 for r in rows if r.get(col) not in (None, "")) / len(rows) if rows else 1.0


def uniqueness(rows: list[dict], col: str) -> float:
    vals = [r.get(col) for r in rows]
    return len(set(vals)) / len(vals) if vals else 1.0


def column_values(rows: list[dict], col: str, pred) -> float:
    return sum(1 for r in rows if r.get(col) is not None and pred(r[col])) / len(rows) if rows else 1.0
