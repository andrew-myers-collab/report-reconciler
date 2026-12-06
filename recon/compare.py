"""Compare two tables: counts, keys, values, and column totals."""
from dataclasses import dataclass, field
from decimal import Decimal

from .config import ReconError
from .normalize import norm_key, typed, values_equal

IDS = ["REC001", "REC002", "REC003", "REC004", "REC005",
       "REC006", "REC007", "REC008", "REC009", "REC010"]
SEVERITY = {i: "error" for i in IDS}
SEVERITY.update(REC009="warning", REC010="info")
BAD = object()  # marks a value that failed to parse
EXAMPLES = 5


@dataclass
class Result:
    rows_left: int = 0
    rows_right: int = 0
    counts: dict = field(default_factory=lambda: {i: 0 for i in IDS})
    examples: dict = field(default_factory=lambda: {i: [] for i in IDS})
    totals: list = field(default_factory=list)  # (column, left, right, diff, tol, ok)
    matched: int = 0
    diffs: list = field(default_factory=list)  # (check_id, key, column, left, right, diff)

    @property
    def status(self):
        bad = any(SEVERITY[i] == "error" and self.counts[i] > 0 for i in IDS)
        return "NOT RECONCILED" if bad else "RECONCILED"

    def add(self, cid, example, diff_row):
        self.counts[cid] += 1
        if len(self.examples[cid]) < EXAMPLES:
            self.examples[cid].append(example)
        self.diffs.append((cid,) + diff_row)


def _s(value):
    return "" if value is None else str(value)


def _side(side, rows, key_names, col_names, cfg, res):
    """Type one side. Return (rows grouped by key, column sums)."""
    by_key, sums = {}, {c: Decimal(0) for c in col_names if cfg.col(c).type == "number"}
    for n, row in enumerate(rows, 1):
        vals = {}
        for c, actual in col_names.items():
            raw = row.get(actual)
            try:
                v = typed(raw, cfg.col(c).type, cfg.trim, cfg.casefold)
            except ValueError as exc:
                vals[c] = BAD
                res.add("REC008", f"{side} row {n} {c}: {exc}",
                        (f"{side} row {n}", c, raw if side == "left" else "",
                         raw if side == "right" else "", ""))
                continue
            vals[c] = v
            if c in sums and v is not None:
                sums[c] += v
        key = tuple(norm_key(row.get(k), cfg.casefold) for k in key_names)
        if None in key:
            res.add("REC005", f"{side} row {n}", (f"{side} row {n}", "", "", "", ""))
        else:
            by_key.setdefault(key, []).append(vals)
    return by_key, sums


def reconcile(cfg, left, right):
    """Compare two (columns, rows) tables. Raise ReconError (REC090) on a missing key column."""
    (lcols, lrows), (rcols, rrows) = left, right
    res = Result(len(lrows), len(rrows))
    lkeys, rkeys = list(cfg.keys), [cfg.right_name(k) for k in cfg.keys]
    for side, cols, names in (("left", lcols, lkeys), ("right", rcols, rkeys)):
        for k in names:
            if k not in cols:
                raise ReconError(f"key column '{k}' missing on {side}", "REC090")
    lnames, rnames = {}, {}
    for c in cfg.compared():
        rn = cfg.right_name(c)
        lok, rok = c in lcols, rn in rcols
        for ok, side, name in ((lok, "left", c), (rok, "right", rn)):
            if not ok:
                res.add("REC009", f"{side}:{name}", ("", name, "", "", ""))
        if lok and rok:
            lnames[c], rnames[c] = c, rn
    if res.rows_left != res.rows_right:
        res.add("REC001", f"left {res.rows_left}, right {res.rows_right}",
                ("", "", res.rows_left, res.rows_right, res.rows_left - res.rows_right))
    lmap, lsums = _side("left", lrows, lkeys, lnames, cfg, res)
    rmap, rsums = _side("right", rrows, rkeys, rnames, cfg, res)
    j = "|".join
    for k in sorted(set(lmap) - set(rmap)):
        res.add("REC002", j(k), (j(k), "", "", "", ""))
    for k in sorted(set(rmap) - set(lmap)):
        res.add("REC003", j(k), (j(k), "", "", "", ""))
    dups = {k for m in (lmap, rmap) for k, v in m.items() if len(v) > 1}
    for k in sorted(dups):
        res.add("REC004", j(k), (j(k), "", "", "", ""))
    diff_cols = {}
    for k in sorted(set(lmap) & set(rmap)):
        if k in dups:
            continue
        res.matched += 1
        for c in lnames:
            lv, rv = lmap[k][0][c], rmap[k][0][c]
            if lv is BAD or rv is BAD:
                continue
            ok, diff = values_equal(lv, rv, cfg.col(c))
            if not ok:
                diff_cols[c] = diff_cols.get(c, 0) + 1
                res.add("REC006", f"{j(k)} {c}: {_s(lv)} vs {_s(rv)}",
                        (j(k), c, _s(lv), _s(rv), _s(diff)))
    for c in lsums:
        diff = lsums[c] - rsums[c]
        tol = cfg.col(c).total_abs_tol
        ok = abs(diff) <= tol
        res.totals.append((c, lsums[c], rsums[c], diff, tol, ok))
        if not ok:
            res.add("REC007", f"{c}: {diff}", ("", c, lsums[c], rsums[c], diff))
        elif diff_cols.get(c):
            res.add("REC010", f"{c}: total agrees, {diff_cols[c]} key differences",
                    ("", c, lsums[c], rsums[c], diff))
    return res
