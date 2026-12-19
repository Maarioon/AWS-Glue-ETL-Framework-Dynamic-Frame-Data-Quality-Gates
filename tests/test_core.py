from dq.gate import run
from dq.rules import column_values, is_complete, uniqueness


def row(i, acct="a", amt=10):
    return {"transaction_id": f"t{i}", "account_id": acct, "amount": amt}


def test_rules():
    rows = [{"x": 1}, {"x": None}, {"x": 1}]
    assert round(is_complete(rows, "x"), 2) == 0.67
    assert round(uniqueness(rows, "x"), 2) == 0.67
    assert column_values([{"v": 5}, {"v": -1}], "v", lambda v: v > 0) == 0.5


def test_below_tolerance_continues_with_quarantine():
    rows = [row(i) for i in range(200)] + [row(999, amt=-5)]
    out = run(rows, tolerance=0.01)
    assert not out["halt"] and len(out["quarantine"]) == 1 and out["failures"]["amount > 0"] == 1


def test_above_tolerance_halts():
    rows = [row(i) for i in range(90)] + [row(100 + i, acct="") for i in range(10)]
    out = run(rows)
    assert out["halt"] and out["failure_share"] == 0.1


def test_duplicates_are_quarantined():
    out = run([row(1), row(1)], tolerance=0.9)
    assert len(out["good"]) == 1 and out["quarantine"][0]["failed"] == ["transaction_id unique"]
