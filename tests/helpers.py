"""Shared fixtures for the tests."""
import contextlib
import csv
import io
import json
import sqlite3
from pathlib import Path

from recon import cli
from recon.compare import reconcile
from recon.config import load_config
from recon.sources import load_source

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
HEADER = ["order_id", "line_no", "qty", "amount"]
BASE = [["A", "1", "5", "10.00"], ["A", "2", "3", "20.00"], ["B", "1", "2", "30.00"]]


def write_csv(path, header, rows, bom=False, delim=","):
    with open(path, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as fh:
        w = csv.writer(fh, delimiter=delim, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def make_db(path, header, rows):
    conn = sqlite3.connect(path)
    conn.execute(f"CREATE TABLE t ({', '.join(header)})")
    conn.executemany(f"INSERT INTO t VALUES ({','.join('?' * len(header))})", rows)
    conn.commit()
    conn.close()


def base_config(**over):
    cfg = {"name": "fixture", "left": {"type": "csv", "path": "l.csv"},
           "right": {"type": "csv", "path": "r.csv"}, "keys": ["order_id", "line_no"],
           "map": {"qty": "qty", "amount": "amount"},
           "columns": {"qty": {"type": "number"},
                       "amount": {"type": "number", "abs_tol": 0.01, "total_abs_tol": 0.05}}}
    cfg.update(over)
    return cfg


def setup(d, left=BASE, right=BASE, lheader=HEADER, rheader=HEADER, **over):
    """Write l.csv, r.csv and config.json into d. Return the config path."""
    d = Path(d)
    write_csv(d / "l.csv", lheader, left)
    write_csv(d / "r.csv", rheader, right)
    path = d / "config.json"
    path.write_text(json.dumps(base_config(**over)), encoding="utf-8")
    return path


def recon(d, **kw):
    cfg = load_config(setup(d, **kw))
    return cfg, reconcile(cfg, load_source(cfg.left, cfg), load_source(cfg.right, cfg))


def cli_run(*args):
    """Run the CLI. Return (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main([str(a) for a in args])
        except SystemExit as exc:  # argparse errors
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def run_args(cfg_path, out_dir, by="Prep"):
    return ["run", "--config", cfg_path, "--prepared-by", by, "--date", "2026-12-01",
            "--out-dir", out_dir]
