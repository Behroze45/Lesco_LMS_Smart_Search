# Architecture foundation

This branch introduces a small, incremental foundation while preserving the
existing CLI and Streamlit search flow.

## What changed

- Environment-backed settings for database URL, local model endpoint/name, and
  bounded result defaults.
- A schema registry built from the current SQLAlchemy development models.
  Entity fields, labels, inferred data types, filter/sort permissions, and
  known relationships are centralized there.
- Search validation and query field resolution now consume the registry
  instead of maintaining separate field allowlists.
- A small SQLAlchemy data-access adapter exposes a managed session scope for
  future API/service integration.
- Existing SQLite behavior remains the default.

## Important boundary

The registry currently describes only the synthetic development models
(case, advocate, and consumer). It is not a verified representation of the
production LMS Oracle schema. Do not point this branch at production.
Oracle integration still requires an approved read-only test connection,
the correct SQLAlchemy Oracle driver, verified table/column mappings, and
integration tests. The configuration setting alone does not make Oracle
integration production-ready.

## Configuration

Copy .env.example to .env and adjust local values. Never commit .env or
put credentials in source control. DATABASE_URL is optional for SQLite and
required when DATABASE_TYPE=oracle.

## Next milestone

Verify the actual LMS API contract and approved Oracle schema, then implement
a dedicated LMS API adapter or Oracle read-only adapter against verified
metadata. Keep the current manual LMS search behavior independent of the
Smart Search service.
