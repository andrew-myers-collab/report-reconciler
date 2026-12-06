"""Command line: run, signoff, verify."""
import argparse
import json
import sys
from pathlib import Path

from .compare import SEVERITY, reconcile
from .config import ReconError, load_config
from .normalize import parse_date
from .signoff import MEANINGS, add_signoff, verify
from .sources import load_source
from .summary import MESSAGE, build_summary, dstr, write_outputs


def iso_date(text):
    try:
        if parse_date(text) is None:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a YYYY-MM-DD date")
    return text


def nonneg_int(text):
    if not text.isdigit():
        raise argparse.ArgumentTypeError("must be a whole number, 0 or more")
    return int(text)


def build_parser():
    p = argparse.ArgumentParser(prog="recon", description="Reconcile two reports.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="compare the two sources in a config")
    r.add_argument("--config", required=True)
    r.add_argument("--prepared-by", required=True)
    r.add_argument("--date", required=True, type=iso_date)
    r.add_argument("--out-dir", default="recon_out")
    r.add_argument("--max-diffs", type=nonneg_int, default=1000)
    r.add_argument("--format", choices=("text", "json"), default="text")
    s = sub.add_parser("signoff", help="add a review record to a summary")
    s.add_argument("summary")
    s.add_argument("--reviewer", required=True)
    s.add_argument("--date", required=True, type=iso_date)
    s.add_argument("--meaning", required=True, choices=MEANINGS)
    s.add_argument("--comment")
    v = sub.add_parser("verify", help="check the hashes of a summary")
    v.add_argument("summary")
    v.add_argument("--config")
    return p


def _table(rows):
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return ["  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip() for r in rows]


def format_text(cfg, summary, out_dir):
    lines = [f"left {summary['inputs']['left']['rows']} rows ({cfg.left.type})  "
             f"right {summary['inputs']['right']['rows']} rows ({cfg.right.type})"]
    for c in summary["checks"]:
        if c["count"] == 0:
            continue
        first = ", ".join(c["examples"][:2]) + (", ..." if c["count"] > 2 else "")
        lines.append(f"{c['id']} {c['severity']:<5}  {MESSAGE[c['id']]}: {c['count']} (first: {first})")
    rows = [["column", "left", "right", "diff", "tol", "ok"]]
    rows += [[t["column"], t["left"], t["right"], t["diff"], t["tol"], "yes" if t["ok"] else "no"]
             for t in summary["totals"]]
    lines += _table(rows)
    lines.append(f"matched keys {summary['matched_keys']}")
    lines.append(f"status {summary['status']}")
    lines.append(f"wrote {out_dir}/summary.json, summary.md, differences.csv")
    return "\n".join(lines)


def cmd_run(a):
    cfg = load_config(a.config)
    res = reconcile(cfg, load_source(cfg.left, cfg), load_source(cfg.right, cfg))
    summary = build_summary(cfg, res, a.prepared_by, a.date)
    out_dir = Path(a.out_dir)
    write_outputs(out_dir, summary, res.diffs, a.max_diffs)
    if a.format == "json":
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print(format_text(cfg, summary, a.out_dir.replace("\\", "/")))
    return 0 if res.status == "RECONCILED" else 1


def cmd_signoff(a):
    rec = add_signoff(a.summary, a.reviewer, a.date, a.meaning, a.comment)
    print(f"signoff {rec['meaning']} by {rec['reviewer']} ({rec['sha256']})")
    return 0


def cmd_verify(a):
    checks = verify(a.summary, a.config)
    for ok, msg in checks:
        print(f"{'ok  ' if ok else 'FAIL'} {msg}")
    bad = sum(1 for ok, _ in checks if not ok)
    print("verify OK" if not bad else f"verify FAILED ({bad} mismatches)")
    return 0 if not bad else 1


def main(argv=None):
    a = build_parser().parse_args(argv)
    try:
        return {"run": cmd_run, "signoff": cmd_signoff, "verify": cmd_verify}[a.cmd](a)
    except ReconError as exc:
        label = "REC090 error" if exc.code == "REC090" else "error"
        print(f"{label}  {exc}", file=sys.stderr)
        return 2
