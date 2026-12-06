"""Build the summary, hash it, and write JSON, Markdown, and differences CSV."""
import csv
import hashlib
import json

from .compare import IDS, SEVERITY

SCHEMA = "recon-summary/1"
MESSAGE = {
    "REC001": "row counts differ",
    "REC002": "left-only keys",
    "REC003": "right-only keys",
    "REC004": "duplicate keys",
    "REC005": "null or blank keys",
    "REC006": "value differences beyond tolerance",
    "REC007": "column totals differ beyond tolerance",
    "REC008": "values that cannot be parsed",
    "REC009": "mapped columns missing on one side",
    "REC010": "offsetting differences: total agrees but keys differ",
}


def canonical(obj):
    """Canonical JSON bytes used for every hash."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def dstr(value):
    return format(value, "f")


def content_hash(summary):
    body = {k: v for k, v in summary.items() if k not in ("content_sha256", "signoffs")}
    return sha_bytes(canonical(body))


def _input(src, rows):
    info = {"type": src.type, "path": src.path, "sha256": sha_file(src.abs_path), "rows": rows}
    if src.type == "sqlite":
        info["query_sha256"] = sha_bytes(src.query.encode("utf-8"))
    return info


def build_summary(cfg, res, prepared_by, date):
    summary = {
        "schema": SCHEMA,
        "name": cfg.name,
        "config_sha256": cfg.sha256,
        "inputs": {"left": _input(cfg.left, res.rows_left),
                   "right": _input(cfg.right, res.rows_right)},
        "checks": [{"id": i, "severity": SEVERITY[i], "count": res.counts[i],
                    "examples": res.examples[i]} for i in IDS],
        "totals": [{"column": c, "left": dstr(lv), "right": dstr(rv), "diff": dstr(d),
                    "tol": dstr(t), "ok": ok} for c, lv, rv, d, t, ok in res.totals],
        "matched_keys": res.matched,
        "status": res.status,
        "prepared_by": prepared_by,
        "prepared_date": date,
    }
    summary["content_sha256"] = content_hash(summary)
    summary["signoffs"] = []
    return summary


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def to_markdown(s):
    lines = [f"# Reconciliation summary: {s['name']}", "",
             f"Status: **{s['status']}**", "",
             f"Prepared by {s['prepared_by']} on {s['prepared_date']}.", "",
             f"Content hash: `{s['content_sha256']}`", "",
             "## Inputs", "", "| side | type | path | rows | sha256 |", "|---|---|---|---|---|"]
    for side in ("left", "right"):
        i = s["inputs"][side]
        lines.append(f"| {side} | {i['type']} | {_cell(i['path'])} | {i['rows']} | `{i['sha256']}` |")
    lines += ["", "## Checks", "", "| id | severity | count | examples |", "|---|---|---|---|"]
    for c in s["checks"]:
        lines.append(f"| {c['id']} | {c['severity']} | {c['count']} | {_cell('; '.join(c['examples']))} |")
    lines += ["", "## Totals", "", "| column | left | right | diff | tol | ok |", "|---|---|---|---|---|---|"]
    for t in s["totals"]:
        lines.append(f"| {_cell(t['column'])} | {t['left']} | {t['right']} | {t['diff']} | "
                     f"{t['tol']} | {'yes' if t['ok'] else 'no'} |")
    lines += ["", f"Matched keys: {s['matched_keys']}", "", "## Sign-offs", ""]
    if s["signoffs"]:
        lines += ["| reviewer | date | meaning | comment | sha256 |", "|---|---|---|---|---|"]
        for r in s["signoffs"]:
            lines.append(f"| {_cell(r['reviewer'])} | {r['date']} | {r['meaning']} | "
                         f"{_cell(r['comment'])} | `{r['sha256']}` |")
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def write_summary(json_path, summary):
    """Write summary.json and rewrite summary.md next to it."""
    with open(json_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    with open(json_path.with_name("summary.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(to_markdown(summary))


def write_differences(path, diffs, max_diffs):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["check_id", "key", "column", "left", "right", "diff"])
        for row in diffs[:max_diffs]:
            w.writerow(row)


def write_outputs(out_dir, summary, diffs, max_diffs):
    out_dir.mkdir(parents=True, exist_ok=True)
    write_summary(out_dir / "summary.json", summary)
    write_differences(out_dir / "differences.csv", diffs, max_diffs)
