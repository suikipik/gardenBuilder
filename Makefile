.PHONY: install dev dev-api dev-web check e2e

install:
	cd backend && uv sync --locked
	cd frontend && npm ci

# Lance l'API (8000) et le frontend (5173) ; Ctrl+C arrête les deux.
dev:
	@$(MAKE) -j2 dev-api dev-web

dev-api:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

dev-web:
	cd frontend && npm run dev

check:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest
	cd frontend && npm run build

e2e:
	cd frontend && npm run test:e2e
