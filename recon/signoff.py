"""Sign-off records (named, hashed review records) and the verify command."""
import json
from pathlib import Path

from .config import ReconError, load_config
from .summary import SCHEMA, canonical, content_hash, sha_bytes, sha_file, write_summary

MEANINGS = ("approved", "rejected")


def load_summary(path):
    try:
        with open(path, encoding="utf-8") as fh:
            s = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ReconError(f"cannot read summary {path}: {exc}")
    if not (isinstance(s, dict) and s.get("schema") == SCHEMA
            and isinstance(s.get("signoffs"), list) and "content_sha256" in s):
        raise ReconError(f"{path} is not a {SCHEMA} file")
    return s


def record_hash(rec):
    return sha_bytes(canonical({k: v for k, v in rec.items() if k != "sha256"}))


def check_chain(s):
    """Return a list of mismatch messages for the summary and its sign-offs."""
    problems = []
    content = content_hash(s)
    if s["content_sha256"] != content:
        problems.append(f"content_sha256: stored {s['content_sha256']}, computed {content}")
    prev = s["content_sha256"]
    for n, rec in enumerate(s["signoffs"], 1):
        if not isinstance(rec, dict):
            problems.append(f"signoff {n}: not a record")
            break
        if rec.get("summary_sha256") != s["content_sha256"]:
            problems.append(f"signoff {n}: summary_sha256 does not match the summary")
        if rec.get("prev_sha256") != prev:
            problems.append(f"signoff {n}: prev_sha256 breaks the chain")
        if rec.get("sha256") != record_hash(rec):
            problems.append(f"signoff {n}: sha256 does not match the record")
        prev = rec.get("sha256")
    return problems


def add_signoff(path, reviewer, date, meaning, comment=None):
    """Append a review record. Raise ReconError when a rule fails."""
    path = Path(path)
    s = load_summary(path)
    if check_chain(s):
        raise ReconError("summary hash does not match its content (file was edited)")
    if reviewer.strip().casefold() == str(s["prepared_by"]).strip().casefold():
        raise ReconError("reviewer must differ from the preparer")
    if meaning not in MEANINGS:
        raise ReconError("meaning must be approved or rejected")
    if meaning == "approved" and s["status"] != "RECONCILED" and not (comment or "").strip():
        raise ReconError("approving a NOT RECONCILED summary needs --comment with the reason")
    rec = {"reviewer": reviewer, "date": date, "meaning": meaning, "comment": comment or "",
           "summary_sha256": s["content_sha256"],
           "prev_sha256": s["signoffs"][-1]["sha256"] if s["signoffs"] else s["content_sha256"]}
    rec["sha256"] = record_hash(rec)
    s["signoffs"].append(rec)
    write_summary(path, s)
    return rec


def verify(path, config_path=None):
    """Return a list of (ok, message). Raise ReconError for a bad file."""
    s = load_summary(path)
    checks = []
    problems = check_chain(s)
    checks.append((not problems, "summary and sign-off hashes"))
    checks += [(False, p) for p in problems]
    if config_path:
        cfg = load_config(config_path)
        checks.append((cfg.sha256 == s.get("config_sha256"), "config file hash"))
        inputs = s.get("inputs") or {}
        for side in ("left", "right"):
            src, stored = getattr(cfg, side), inputs.get(side) or {}
            if not src.abs_path.is_file():
                checks.append((False, f"{side} input file is missing: {src.path}"))
                continue
            checks.append((sha_file(src.abs_path) == stored.get("sha256"), f"{side} input file hash"))
            if src.type == "sqlite":
                qh = sha_bytes(src.query.encode("utf-8"))
                checks.append((qh == stored.get("query_sha256"), f"{side} query hash"))
    return checks
