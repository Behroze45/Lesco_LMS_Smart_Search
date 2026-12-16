# Oracle physical-column coverage audit

## Purpose

The reviewed Oracle registry is intentionally fail-closed. Passing the runtime
mapping validator proves that the currently mapped subset matches Oracle
metadata; it does not prove that every physical column in every LMS table has
been mapped.

Run the metadata-only coverage audit after exporting the complete Oracle
dictionary catalogue:

```cmd
uv run python -m scripts.export_oracle_full_schema_inventory
uv run python -m scripts.audit_oracle_field_coverage
uv run python -m pytest -q
uv run ruff check app tests scripts
```

The export uses Oracle dictionary views under the read-only transaction guard.
It does not select business rows or change the database. The audit then reads
the local JSON export and the explicit `ORACLE_ENTITIES` registry; it makes no
database connection.

## Output

Files are written under `.local_audit/field_coverage/` and must remain local:

- `oracle_physical_column_coverage.csv`: one row for every physical column.
- `oracle_physical_column_coverage.md`: aggregate counts and interpretation.

## Classification

| Status | Meaning |
|---|---|
| `mapped_allowlisted` | Explicit registry mapping exists and is displayable. |
| `mapped_restricted_projection` | Mapped but not displayable by default; filter-only. |
| `internal_key_only` | Identity key retained internally only when no explicit displayable field mapping exists. |
| `unmapped_column_review_required` | Column belongs to a mapped table but has no explicit field mapping. |
| `table_not_in_registry` | Table is outside the current allowlist and needs table-level classification. |

Unmapped does not mean unused, non-sensitive, or safe to expose. Each item
requires classification as displayable, detail-only, filterable, sensitive,
lookup/relationship-backed, or intentionally excluded. The audit never adds
columns to the allowlist.

This is physical-column coverage, not complete UI/report parity. UI labels,
lookup meanings, relationship integrity, report formulas, document actions,
and pagination still require their own evidence and tests.
