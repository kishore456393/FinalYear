---
name: write-tests
description: Write pytest/Playwright tests following project conventions, including fixtures for fake camera streams, recorded tracks, and multi-tenant data.
---
# Conventions
- pytest + pytest-asyncio; tests mirror source layout under tests/.
- Fixtures: test DB (transaction rollback), two orgs (for isolation tests), manager and non-manager users.
- CV tests use recorded short clips / serialized track histories in tests/fixtures/, never live cameras.
- Cover: happy path, validation errors, auth failures, cross-org access, edge cases (track loss, low confidence).
- Frontend: Playwright for login, alert list, review flow.
- Keep tests deterministic: seed RNG, no network, no sleeps (use fake clocks).
