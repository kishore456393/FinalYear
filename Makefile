up:        ; docker compose up -d --build
down:      ; docker compose down
test:      ; cd services/api && pytest -q ; cd ../inference && pytest -q ; cd ../web && npm test --if-present
lint:      ; ruff check services && ruff format --check services && cd services/web && npm run lint --if-present
migrate:   ; docker compose run --rm api alembic upgrade head
revision:  ; docker compose run --rm api alembic revision --autogenerate -m "$(m)"
audit:     ; pip-audit ; cd services/web && npm audit --audit-level=high
