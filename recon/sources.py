"""Load rows from a CSV file or from a read-only sqlite query."""
import csv
import re
import sqlite3
from pathlib import Path

from .config import ReconError

_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ,
            sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}


def _refuse(msg):
    return ReconError(msg, "REC090")


def strip_comments(sql):
    """Remove -- and /* */ comments. Text inside quotes stays."""
    out, i, n = [], 0, len(sql)
    while i < n:
        c = sql[i]
        if c in "'\"`":
            j = i + 1
            while j < n:
                if sql[j] == c:
                    if j + 1 < n and sql[j + 1] == c:  # doubled quote
                        j += 2
                        continue
                    break
                j += 1
            out.append(sql[i:j + 1])
            i = j + 1
        elif sql.startswith("--", i):
            j = sql.find("\n", i)
            i = n if j < 0 else j
        elif sql.startswith("/*", i):
            j = sql.find("*/", i + 2)
            i = n if j < 0 else j + 2
            out.append(" ")
        else:
            out.append(c)
            i += 1
    return "".join(out)


def check_query(sql):
    """Return the cleaned query, or raise REC090 when it is not one SELECT."""
    text = strip_comments(sql).strip()
    if text.endswith(";"):
        text = text[:-1].rstrip()
    if ";" in text:
        raise _refuse("query refused: more than one statement")
    if not re.match(r"(?is)(select|with)\b", text):
        raise _refuse("query refused: it must start with SELECT or WITH")
    return text


def open_readonly(path):
    """Open a database read-only and block everything except reads."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.execute("PRAGMA query_only = ON")
    return conn


def load_csv(path, delimiter, encoding):
    try:
        with open(path, encoding=encoding, newline="") as fh:
            reader = csv.DictReader(fh, delimiter=delimiter)
            columns = list(reader.fieldnames or [])
            rows = [{k: v for k, v in row.items() if k is not None} for row in reader]
    except FileNotFoundError:
        raise _refuse(f"file not found: {path}")
    except (OSError, UnicodeError, csv.Error, LookupError) as exc:
        raise _refuse(f"cannot read CSV {path}: {exc}")
    return columns, rows


def load_sqlite(path, query):
    clean = check_query(query)
    if not Path(path).is_file():
        raise _refuse(f"file not found: {path}")
    conn = None
    try:
        conn = open_readonly(path)
        conn.set_authorizer(
            lambda action, *a: sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY)
        cur = conn.execute(clean)
        columns = [d[0] for d in cur.description or []]
        rows = [{c: (None if v is None else str(v)) for c, v in zip(columns, rec)}
                for rec in cur.fetchall()]
    except sqlite3.Error as exc:
        raise _refuse(f"query failed on {path}: {exc}")
    finally:
        if conn is not None:
            conn.close()
    return columns, rows


def load_source(src, cfg):
    """Return (columns, rows). Every value is text or None."""
    if src.type == "csv":
        return load_csv(src.abs_path, cfg.delimiter, cfg.encoding)
    return load_sqlite(src.abs_path, src.query)
