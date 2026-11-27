---
name: db-migration
description: Create and verify an Alembic migration for schema changes, including org_id, indexes, pgvector indexes, and safe rollbacks.
---
# Steps
1. Update docs/DATA_MODEL.md first.
2. Change SQLAlchemy models; run `make revision m="short description"`.
3. Review the generated migration by hand: org_id present, FKs, indexes on (org_id, timestamp) and filter columns, HNSW index for embeddings.
4. Provide a working downgrade. Never edit an already-applied migration; add a new one.
5. Test: `make migrate`, run tests, then downgrade one step and upgrade again.
6. Never drop columns/tables with data without explicit approval.
