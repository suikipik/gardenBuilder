.PHONY: install dev dev-api dev-web check check-api check-web telephone claude-telephone

install:
	cd backend && uv sync --locked
	cd frontend && npm ci

# Lance l'API (8000) et le frontend (5173) ; Ctrl+C arrête les deux.
dev:
	@$(MAKE) -j2 dev-api dev-web

dev-api:
	cd backend && uv run uvicorn --factory app.main:create_app --reload --port 8000

dev-web:
	cd frontend && npm run dev

check: check-api check-web

check-api:
	cd backend && uv run ruff check . && uv run ruff format --check .

check-web:
	cd frontend && npm run build

# Application sur le téléphone, par Tailscale ; à relancer pour la mettre à jour.
telephone:
	scripts/telephone.sh

# Claude Code sur ce dossier, piloté depuis l'appli Claude du téléphone.
claude-telephone:
	scripts/claude-telephone.sh
