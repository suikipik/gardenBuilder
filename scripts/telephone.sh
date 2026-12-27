#!/usr/bin/env bash
# Met l'application à disposition du téléphone, partout, par le réseau privé Tailscale.
#   scripts/telephone.sh          installe, ou met à jour après un changement du code
#   scripts/telephone.sh --off    retire le service et l'adresse ; les données restent
# JAMAIS « tailscale funnel » : l'application deviendrait publique.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/service.sh"
PORT=8742
HTTPS_PORT=8443

if [ "${1:-}" = "--off" ]; then
  tailscale serve --https=$HTTPS_PORT off 2>/dev/null || true
  remove_service server
  echo "Service et adresse retirés. Les données sont intactes."; exit 0
fi

for tool in uv npm tailscale sqlite3; do
  command -v $tool >/dev/null || { echo "Il manque $tool."; exit 1; }
done
tailscale status >/dev/null 2>&1 || { echo "Ouvrez Tailscale sur le Mac et connectez-vous."; exit 1; }

# Nom du Mac et compte autorisé.
read -r NAME OWNER < <(tailscale status --json | python3 -c '
import json, sys
status = json.load(sys.stdin)
me = status["Self"]
print(me["DNSName"].rstrip("."), status["User"][str(me["UserID"])]["LoginName"])')
# Ce que le port HTTPS sert déjà.
serve_state() {
  tailscale serve status --json | python3 -c '
import json, sys
state, port, target = json.load(sys.stdin) or {}, sys.argv[1], sys.argv[2]
if any(on and name.endswith(":" + port) for name, on in (state.get("AllowFunnel") or {}).items()):
    print("public")
elif any(handler.get("Proxy") != target
         for name, site in (state.get("Web") or {}).items() if name.endswith(":" + port)
         for handler in site["Handlers"].values()):
    print("occupied")
else:
    print("ok")' "$HTTPS_PORT" "http://127.0.0.1:$PORT"
}
case "$(serve_state)" in
  public) echo "ARRÊT : le port $HTTPS_PORT est public (Funnel)."; exit 1 ;;
  occupied) echo "ARRÊT : le port $HTTPS_PORT sert déjà une autre application."; exit 1 ;;
esac

if [ -f "$ROOT/data/garden.sqlite3" ]; then
  mkdir -p "$ROOT/data/sauvegardes"
  COPY="$ROOT/data/sauvegardes/garden-$(date +%Y%m%d-%H%M%S).sqlite3"
  sqlite3 "$ROOT/data/garden.sqlite3" ".backup '$COPY'"
  echo "Sauvegarde : $COPY"
fi

# Dossier à part : `make check` ne change pas l'interface en service.
cd "$ROOT/frontend"
[ -d node_modules ] || npm ci --silent
npx tsc --noEmit
npx vite build --outDir "$ROOT/data/web" --emptyOutDir --logLevel warn
cd "$ROOT/backend"
uv sync --frozen --group voice -q

SERVICE_PATH="$(dirname "$(command -v uv)"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
start_service server "$ROOT/backend" "GARDEN_WEB_DIR=$ROOT/data/web
GARDEN_TAILSCALE_USER=$OWNER
PYTHONUNBUFFERED=1" \
  "$(command -v uv)" run --frozen --group voice uvicorn --factory app.main:create_app \
  --host 127.0.0.1 --port $PORT --no-proxy-headers

for _ in $(seq 1 60); do
  curl -sf -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null && break
  sleep 0.5
done
tailscale serve --bg --https=$HTTPS_PORT "http://127.0.0.1:$PORT" >/dev/null
if [ "$(serve_state)" != ok ]; then
  tailscale serve --https=$HTTPS_PORT off
  echo "ARRÊT : adresse publique, retirée."; exit 1
fi

URL="https://$NAME:$HTTPS_PORT"
FAILED=0
check() { # libellé, code attendu, arguments de curl
  local label="$1" expected="$2" code; shift 2
  code=$(curl -s -o /dev/null -m 20 -w '%{http_code}' "$@" || true)
  if [ "$code" = "$expected" ]; then echo "  ✓ $label"; else echo "  ✗ $label (reçu $code)"; FAILED=1; fi
}
check "service local" 200 "http://127.0.0.1:$PORT/api/health"
check "page par Tailscale" 200 "$URL/"
check "compte inconnu refusé" 403 -H "X-Forwarded-For: 100.64.0.9" "http://127.0.0.1:$PORT/"
[ $FAILED = 0 ] || { echo "Journal : $LOGS/server.log"; exit 1; }

uv run -q --no-project --with segno==1.6.6 python -c '
import sys, segno
segno.make(sys.argv[1], error="m").terminal(compact=True)' "$URL/"
echo "Prêt : $URL"
echo "Sur le téléphone, Tailscale activé : scannez, puis menu ⋮ → « Installer l'application »."
if lsof -nP -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Attention : « make dev » semble tourner (port 8000). Arrêtez-le : un seul serveur doit écrire dans les données."
fi
