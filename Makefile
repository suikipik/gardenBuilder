.PHONY: install hooks dev dev-api dev-web check check-api check-web check-private telephone

install: hooks
	cd backend && uv sync --locked
	cd frontend && npm ci

# Bloque l'envoi de données privées sur GitHub ; vaut pour tous les worktrees.
hooks:
	git config core.hooksPath "$$(cd "$$(git rev-parse --git-common-dir)/.." && pwd)/.githooks"

# Lance l'API (8000) et le frontend (5173) ; Ctrl+C arrête les deux.
dev:
	@$(MAKE) -j2 dev-api dev-web

dev-api:
	cd backend && uv run uvicorn --factory app.main:create_app --reload --port 8000

dev-web:
	cd frontend && npm run dev

check: check-api check-web check-private

check-api:
	cd backend && uv run ruff check . && uv run ruff format --check .

check-web:
	cd frontend && npm run build

check-private:
	python3 scripts/check_private.py

# Application sur le téléphone, par Tailscale ; à relancer pour la mettre à jour.
telephone:
	scripts/telephone.sh
