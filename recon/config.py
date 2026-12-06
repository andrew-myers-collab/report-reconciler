"""Load and check the JSON config."""
import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

TYPES = ("number", "text", "date")


class ReconError(Exception):
    """An input, config, or query error. The CLI exits with status 2."""

    def __init__(self, msg, code="CONFIG"):
        super().__init__(msg)
        self.code = code


@dataclass
class SourceCfg:
    type: str
    path: str  # path as written in the config
    abs_path: Path
    query: str | None = None


@dataclass
class ColumnCfg:
    type: str = "text"
    abs_tol: Decimal = Decimal(0)
    rel_tol: Decimal = Decimal(0)
    total_abs_tol: Decimal = Decimal(0)


@dataclass
class Config:
    name: str
    left: SourceCfg
    right: SourceCfg
    keys: list
    map: dict = field(default_factory=dict)
    columns: dict = field(default_factory=dict)
    trim: bool = True
    casefold: bool = False
    delimiter: str = ","
    encoding: str = "utf-8-sig"
    sha256: str = ""

    def right_name(self, left_col):
        return self.map.get(left_col, left_col)

    def compared(self):
        """Left names of the compared non-key columns."""
        names = list(self.map) + [c for c in self.columns if c not in self.map]
        return [c for c in dict.fromkeys(names) if c not in self.keys]

    def col(self, name):
        return self.columns.get(name) or ColumnCfg()


def _tol(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise ReconError(f"{label} must be a number")
    value = Decimal(value)
    if value < 0:
        raise ReconError(f"{label} must not be negative")
    return value


def _source(raw, side, base):
    if not isinstance(raw, dict):
        raise ReconError(f"'{side}' must be an object")
    kind, path = raw.get("type"), raw.get("path")
    if kind not in ("csv", "sqlite"):
        raise ReconError(f"'{side}.type' must be csv or sqlite")
    if not isinstance(path, str) or not path:
        raise ReconError(f"'{side}.path' is required")
    query = raw.get("query")
    if kind == "sqlite" and not isinstance(query, str):
        raise ReconError(f"'{side}.query' is required for sqlite")
    return SourceCfg(kind, path, (base / path).resolve(), query if kind == "sqlite" else None)


def load_config(path):
    path = Path(path)
    try:
        data = path.read_bytes()
        raw = json.loads(data.decode("utf-8-sig"), parse_float=Decimal)
    except (OSError, ValueError) as exc:
        raise ReconError(f"cannot read config {path}: {exc}")
    if not isinstance(raw, dict):
        raise ReconError("config must be a JSON object")
    base = path.resolve().parent
    keys = raw.get("keys")
    if not (isinstance(keys, list) and keys and all(isinstance(k, str) and k for k in keys)):
        raise ReconError("'keys' must be a non-empty list of column names")
    cmap = raw.get("map", {})
    if not (isinstance(cmap, dict) and all(isinstance(v, str) for v in cmap.values())):
        raise ReconError("'map' must map column names to column names")
    columns = {}
    for name, spec in (raw.get("columns") or {}).items():
        if not isinstance(spec, dict) or spec.get("type", "text") not in TYPES:
            raise ReconError(f"column '{name}': type must be number, text, or date")
        columns[name] = ColumnCfg(
            spec.get("type", "text"),
            _tol(spec.get("abs_tol", 0), f"{name}.abs_tol"),
            _tol(spec.get("rel_tol", 0), f"{name}.rel_tol"),
            _tol(spec.get("total_abs_tol", 0), f"{name}.total_abs_tol"),
        )
    text = raw.get("text") or {}
    csvo = raw.get("csv") or {}
    delimiter = csvo.get("delimiter", ",")
    if not (isinstance(delimiter, str) and len(delimiter) == 1):
        raise ReconError("'csv.delimiter' must be one character")
    return Config(
        name=str(raw.get("name") or path.stem),
        left=_source(raw.get("left"), "left", base),
        right=_source(raw.get("right"), "right", base),
        keys=keys,
        map=cmap,
        columns=columns,
        trim=bool(text.get("trim", True)),
        casefold=bool(text.get("casefold", False)),
        delimiter=delimiter,
        encoding=str(csvo.get("encoding", "utf-8-sig")),
        sha256=hashlib.sha256(data).hexdigest(),
    )
