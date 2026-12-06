# report-reconciler

[![ci](https://github.com/andrew-myers-collab/report-reconciler/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/report-reconciler/actions/workflows/ci.yml)

When a report moves to a new system or a new query, people compare the old and new output by eye. Small key-level differences hide inside totals that look the same. `recon` compares two sources (a CSV file or a read-only sqlite query) by row count, column totals, and each key, with tolerances. It writes a summary that a preparer and a reviewer sign off. The summary is tied to the exact input files by SHA-256 hash.

## Quick start

Python 3.12 or later. No packages to install.

```
python tools/gen_samples.py
python -m recon run --config samples/config.json --prepared-by "Demo Preparer" --date 2026-12-01 --out-dir demo_out
python -m recon signoff demo_out/summary.json --reviewer "Demo Reviewer" --date 2026-12-02 --meaning rejected --comment "Missing lines"
python -m recon verify demo_out/summary.json --config samples/config.json
python -m unittest discover -s tests -t .
```

The `run` command exits 0 (RECONCILED), 1 (NOT RECONCILED), or 2 (config, query, or input error). `signoff` exits 2 when the summary was edited or the reviewer is the preparer. `verify` exits 0 when all hashes match, 1 on a mismatch, 2 for a bad file.

## Config file

Paths are relative to the config file. Example: `samples/config.json`.

| Key | Meaning |
|---|---|
| `name` | Report name. Default: the config file name. |
| `left`, `right` | `{"type":"csv","path":...}` or `{"type":"sqlite","path":...,"query":"SELECT ..."}`. |
| `keys` | Key columns (left names). Right names come from `map`, or are the same. |
| `map` | Left column name to right column name, for compared columns. |
| `columns` | Per column: `type` (`number`, `text`, `date`), `abs_tol`, `rel_tol`, `total_abs_tol`. Default type is `text`; tolerances default to 0. |
| `text` | `trim` (default true) and `casefold` (default false). Keys are always trimmed. |
| `csv` | `delimiter` (default `,`) and `encoding` (default `utf-8-sig`). |

## Compare rules

- A number is a plain decimal (`-12.50`). It is parsed to `decimal.Decimal`. A blank is null. A thousands separator (`1,234`) is refused.
- A date is ISO `YYYY-MM-DD` only.
- Number difference: `d = left - right`. The values agree when `abs(d) <= abs_tol` or `abs(d) <= rel_tol x max(abs(left), abs(right))`.
- Null on both sides is equal. Null on one side is a difference. Blank text is null.
- Text is compared after the `text` options. Dates are compared exactly.
- Column total: the sum of all rows on each side. Duplicate rows count. Nulls are skipped. The totals agree when `abs(left - right) <= total_abs_tol`.
- A key with a duplicate on either side is left out of the value checks.
- Row numbers in messages count data rows from 1.

## Checks

| ID | Severity | Meaning |
|---|---|---|
| REC001 | error | Row counts differ (count = the difference). |
| REC002 | error | Keys only on the left. |
| REC003 | error | Keys only on the right. |
| REC004 | error | Duplicate key on one side (each key counted once). |
| REC005 | error | Null or blank key column (rows). |
| REC006 | error | Value difference beyond tolerance (one per key and column). |
| REC007 | error | Column total differs beyond `total_abs_tol` (columns). |
| REC008 | error | A value cannot be parsed to its type. |
| REC009 | warning | A mapped non-key column is missing on one side. |
| REC010 | info | A total agrees while REC006 found key differences in that column (offsetting errors). |
| REC090 | error | Query refused, file not found, not a database, or key column missing. Exit 2. |

Status is RECONCILED when no error check has a count above 0.

## Summary file and hash chain

`run` writes `summary.json`, `summary.md`, and `differences.csv` (at most `--max-diffs` rows; counts in the summary are always full). The summary lists the SHA-256 of the config and of each input file (the database file and the query text for sqlite).

- `content_sha256`: SHA-256 of the canonical JSON of the summary without `content_sha256` and `signoffs` (`sort_keys`, compact separators, UTF-8).
- Each sign-off holds `summary_sha256` (the content hash), `prev_sha256` (the previous sign-off hash, or the content hash for the first), and its own `sha256` (canonical JSON of the record without `sha256`).
- `verify` recomputes all of these. With `--config` it also recomputes the config and input hashes.

## Sign-off rules

- The reviewer name must differ from the preparer name (case-insensitive).
- `rejected` is allowed and is recorded.
- A NOT RECONCILED summary can be approved only with `--comment` (the reason).
- `signoff` refuses a summary whose hashes do not match its content.
- `summary.md` is rewritten after each sign-off.

A sign-off is a named, hashed review record. It is not an electronic signature. It does not prove who the reviewer is, and this tool makes no claim of 21 CFR Part 11 or other electronic signature compliance.

## Sample output

Real output of `python -m recon run --config samples/config.json --prepared-by "Demo Preparer" --date 2026-12-01 --out-dir demo_out` (exit code 1):

```
left 500 rows (csv)  right 501 rows (sqlite)
REC001 error  row counts differ: 1 (first: left 500, right 501)
REC002 error  left-only keys: 4 (first: ORD-0008|3, ORD-0050|2, ...)
REC003 error  right-only keys: 3 (first: ORD-0251|1, ORD-0251|2, ...)
REC004 error  duplicate keys: 1 (first: ORD-0063|3)
REC005 error  null or blank keys: 1 (first: right row 501)
REC006 error  value differences beyond tolerance: 5 (first: ORD-0003|1 amount: 697.50 vs 699.50, ORD-0003|2 amount: 680.82 vs 678.82, ...)
REC007 error  column totals differ beyond tolerance: 2 (first: amount: -262.120, qty: 13)
REC008 error  values that cannot be parsed: 1 (first: right row 3 qty: not a number: '5.0x')
column  left       right       diff      tol   ok
amount  245773.86  246035.980  -262.120  0.05  no
qty     5241       5228        13        0     no
matched keys 495
status NOT RECONCILED
wrote demo_out/summary.json, summary.md, differences.csv
```

`samples/offset_config.json` compares the CSV with a database that holds only a +2.00 and a -2.00 change. The amount total agrees, REC006 reports 2 differences, and REC010 reports the offset.

## Design notes

- **Decimal.** All numbers are `decimal.Decimal`. Float would make `0.1 + 0.2` differ from `0.3`. JSON tolerances are read as Decimal. Totals are written as strings.
- **Read-only sqlite.** The database opens with `mode=ro` and `PRAGMA query_only = ON`. The query must be one `SELECT` or `WITH` statement after comment removal. A sqlite authorizer also denies every action except reads. A `;` inside a quoted string is refused too. Values are read as text and typed by the config, the same as CSV.
- **Why totals alone do not prove agreement.** Two errors of opposite sign cancel in a total. The tool always runs the key-level check and reports REC010 when a total agrees but keys differ.
- **Sign-off.** The hash chain shows that a summary or sign-off record changed after it was written. It does not show who wrote it.

## Limits

- sqlite and CSV only. No Excel, no other databases, no fuzzy key matching, no joins of more than two sources.
- Exactly two sources. The tool never writes to a database.
- Dates are `YYYY-MM-DD` only (ISO 8601-1:2019 profile; the edition was not re-checked online during the build).
- `verify` cannot detect that the last sign-off was removed from a file. It checks the chain that is present.
- The whole data set is loaded in memory.
- Sign-off is a named record, not an identity-proofed electronic signature.

## References

RFC 4180 (CSV). ISO 8601-1:2019 with Amendment 1:2022 (dates). SQLite documentation: URI file names (`mode=ro`) and the `query_only` pragma.

All data is synthetic.
