"""Write synthetic sample data to samples/. Standard library only. All data is fake."""
import csv
import json
import random
import sqlite3
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "samples"
COLS = ["order_id", "line_no", "qty", "amount", "ship_date"]
QUERY = "SELECT order_id, line_no, qty, amount, ship_date FROM open_orders"
IDS = [f"REC{n:03d}" for n in range(1, 11)]


def make_lines(rng):
    """500 order lines for ORD-0001 to ORD-0250, 1 to 3 lines each."""
    counts = [rng.randint(1, 3) for _ in range(250)]
    while sum(counts) != 500:
        i = rng.randrange(250)
        if sum(counts) < 500 and counts[i] < 3:
            counts[i] += 1
        elif sum(counts) > 500 and counts[i] > 1:
            counts[i] -= 1
    lines = []
    for order, n in enumerate(counts, 1):
        for line_no in range(1, n + 1):
            qty = rng.randint(1, 20)
            price = Decimal(rng.randint(150, 9000)) / 100
            ship = date(2026, 11, 20) + timedelta(days=rng.randint(0, 45))
            lines.append({"order_id": f"ORD-{order:04d}", "line_no": str(line_no),
                          "qty": str(qty), "amount": f"{(qty * price):.2f}",
                          "ship_date": ship.isoformat()})
    return lines


def write_csv(path, lines):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(lines)


def write_db(path, lines):
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE open_orders (order_id TEXT, line_no INTEGER, "
                 "qty TEXT, amount TEXT, ship_date TEXT)")
    conn.executemany("INSERT INTO open_orders VALUES (?,?,?,?,?)",
                     [(r["order_id"], int(r["line_no"]), r["qty"], r["amount"], r["ship_date"])
                      for r in lines])
    conn.commit()
    conn.close()


def bump(line, delta):
    line["amount"] = str(Decimal(line["amount"]) + Decimal(delta))


def plant_defects(rng, lines):
    """Return the right-side lines with planted defects, plus the expected counts."""
    right = [dict(r) for r in lines]
    by_order = {}
    for i, r in enumerate(right):
        by_order.setdefault(r["order_id"], []).append(i)
    pair_order = rng.choice(sorted(o for o, ix in by_order.items() if len(ix) >= 2))
    pair = by_order[pair_order][:2]
    rest = [i for i in range(len(right)) if i not in pair]
    pick = rng.sample(rest, 11)
    missing, dup, changed, tiny, bad = pick[:4], pick[4], pick[5:8], pick[8:10], pick[10]
    bump(right[pair[0]], "2.00")
    bump(right[pair[1]], "-2.00")
    for i, delta in zip(changed, ("0.10", "-0.75", "5.00")):
        bump(right[i], delta)
    for i, delta in zip(tiny, ("0.004", "-0.004")):
        bump(right[i], delta)
    right[bad]["qty"] = "5.0x"
    extra = [{"order_id": "ORD-0251", "line_no": "1", "qty": "4", "amount": "40.00", "ship_date": "2026-12-05"},
             {"order_id": "ORD-0251", "line_no": "2", "qty": "2", "amount": "15.50", "ship_date": "2026-12-05"},
             {"order_id": "ORD-0252", "line_no": "1", "qty": "1", "amount": "9.99", "ship_date": "2026-12-06"}]
    blank = dict(right[rest[0]], order_id="")  # copy of a line with a blank key
    out = [r for i, r in enumerate(right) if i not in missing]
    out += [dict(right[dup])] + extra + [blank]
    return out, len(missing), len(extra)


def total(rows, col):
    """Sum a number column, skipping values that are not numbers."""
    s = Decimal(0)
    for r in rows:
        try:
            s += Decimal(r[col])
        except Exception:
            pass
    return s


def main():
    OUT.mkdir(exist_ok=True)
    rng = random.Random(2026)
    lines = make_lines(rng)
    write_csv(OUT / "old_report.csv", lines)
    write_db(OUT / "new_clean.db", lines)
    right, n_missing, n_extra = plant_defects(rng, lines)
    write_db(OUT / "new.db", right)
    pair_lines = [dict(r) for r in lines]
    # offset db: the CSV data plus only the +2.00 and -2.00 pair
    o_order = next(o for o in sorted({r["order_id"] for r in lines})
                   if sum(1 for r in lines if r["order_id"] == o) >= 2)
    idx = [i for i, r in enumerate(pair_lines) if r["order_id"] == o_order][:2]
    bump(pair_lines[idx[0]], "2.00")
    bump(pair_lines[idx[1]], "-2.00")
    write_db(OUT / "new_offset.db", pair_lines)

    base = {"name": "open-orders-migration", "left": {"type": "csv", "path": "old_report.csv"},
            "right": {"type": "sqlite", "path": "new.db", "query": QUERY},
            "keys": ["order_id", "line_no"],
            "map": {"amount": "amount", "qty": "qty", "ship_date": "ship_date"},
            "columns": {"qty": {"type": "number", "abs_tol": 0},
                        "amount": {"type": "number", "abs_tol": 0.01, "rel_tol": 0, "total_abs_tol": 0.05},
                        "ship_date": {"type": "date"}},
            "text": {"trim": True, "casefold": False},
            "csv": {"delimiter": ",", "encoding": "utf-8-sig"}}

    def cfg(name, db, query=QUERY, cname="open-orders-migration"):
        c = json.loads(json.dumps(base))
        c["name"] = cname
        c["right"] = {"type": "sqlite", "path": db, "query": query}
        (OUT / name).write_text(json.dumps(c, indent=2) + "\n", encoding="utf-8", newline="\n")

    cfg("config.json", "new.db")
    cfg("clean_config.json", "new_clean.db", cname="open-orders-clean")
    cfg("bad_query.json", "new.db", "DELETE FROM open_orders", "open-orders-bad-query")
    cfg("offset_config.json", "new_offset.db", cname="open-orders-offset")

    # Expected counts come from how the defects were planted, not from the tool.
    qty_diff = total(lines, "qty") != total(right, "qty")
    amt_diff = abs(total(lines, "amount") - total(right, "amount")) > Decimal("0.05")
    assert qty_diff and amt_diff, "planted totals must differ"
    zero = {i: 0 for i in IDS}
    main_counts = dict(zero, REC001=abs(len(right) - len(lines)), REC002=n_missing, REC003=n_extra,
                       REC004=1, REC005=1, REC006=5, REC007=2, REC008=1)
    offset_counts = dict(zero, REC006=2, REC010=1)
    expected = {"config.json": {"status": "NOT RECONCILED", "counts": main_counts},
                "clean_config.json": {"status": "RECONCILED", "counts": zero},
                "offset_config.json": {"status": "NOT RECONCILED", "counts": offset_counts}}
    (OUT / "expected.json").write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote samples to {OUT}")


if __name__ == "__main__":
    main()
