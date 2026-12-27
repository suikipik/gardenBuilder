#!/usr/bin/env bash
# Met l'application à disposition du téléphone, partout, par le réseau privé Tailscale.
#   scripts/telephone.sh          installe, ou met à jour après un changement du code
#   scripts/telephone.sh --off    retire le service et l'adresse ; les données restent
# JAMAIS « tailscale funnel » : l'application deviendrait publique.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/service.sh"
PORT=8742
HTTPS_PORT=443

# Le jardin a sa propre machine Tailscale, donc son propre nom. Avec le nom du Mac et un autre port,
# Android le confond avec une appli déjà installée depuis ce Mac et ouvre celle-ci à la place.
NODE_NAME=jardin
NODE_BIN="$(brew --prefix 2>/dev/null || echo /opt/homebrew)/opt/tailscale/bin"
NODE_DIR="$HOME/Library/Application Support/garden-builder/tailscale"
node_tailscale() { "$NODE_BIN/tailscale" --socket="$NODE_DIR/tailscaled.sock" "$@"; }
node_state() {
  node_tailscale status --json 2>/dev/null | python3 -c '
import json, sys
try: print(json.load(sys.stdin)["BackendState"])
except ValueError: print("Stopped")'
}

if [ "${1:-}" = "--off" ]; then
  node_tailscale serve --https=$HTTPS_PORT off 2>/dev/null || true
  remove_service server
  remove_service tailscale
  echo "Service et adresse retirés. Les données sont intactes."
  echo "La machine « $NODE_NAME » reste dans la console Tailscale : supprimez-la si elle ne sert plus."; exit 0
fi

for tool in uv npm sqlite3; do
  command -v $tool >/dev/null || { echo "Il manque $tool."; exit 1; }
done
[ -x "$NODE_BIN/tailscaled" ] || {
  echo "Il manque Tailscale : « brew install tailscale », puis « brew unlink tailscale » si l'appli Tailscale est déjà là."
  exit 1
}

# Sans carte réseau virtuelle : ni droits d'administrateur, ni conflit avec l'appli Tailscale du Mac.
if [ "$(node_state)" = Stopped ]; then
  mkdir -p "$NODE_DIR"; chmod 700 "$NODE_DIR"
  SERVICE_PATH="/usr/bin:/bin"
  start_service tailscale "$NODE_DIR" "" "$NODE_BIN/tailscaled" --tun=userspace-networking \
    --statedir="$NODE_DIR" --socket="$NODE_DIR/tailscaled.sock" --port=0
  for _ in $(seq 1 40); do [ "$(node_state)" != Stopped ] && break; sleep 0.5; done
fi
if [ "$(node_state)" != Running ]; then
  # Affiche le lien de connexion, à ouvrir une seule fois.
  node_tailscale up --hostname="$NODE_NAME" --accept-dns=false --timeout=15s || true
  [ "$(node_state)" = Running ] || { echo "Ouvrez le lien ci-dessus, puis relancez ce script."; exit 1; }
fi

# Nom de la machine et compte autorisé.
read -r NAME OWNER < <(node_tailscale status --json | python3 -c '
import json, sys
status = json.load(sys.stdin)
me = status["Self"]
print(me["DNSName"].rstrip("."), status["User"][str(me["UserID"])]["LoginName"])')
# Ce que le port HTTPS sert déjà.
serve_state() {
  node_tailscale serve status --json | python3 -c '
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

# L'assistant lance Claude Code, la vérification et le déploiement : le service doit trouver les mêmes outils.
# Vrai dossier de Node, car celui de fnm est temporaire et disparaît au redémarrage.
CLAUDE="$(command -v claude || true)"
[ -n "$CLAUDE" ] || echo "Claude Code n'est pas installé : l'assistant de l'application ne répondra pas."
SERVICE_PATH="$(dirname "$(command -v uv)"):$(dirname "$(readlink -f "$(command -v node)")"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
# Sans ce dossier, un déploiement lancé depuis l'application ne retrouverait plus Claude Code.
[ -z "$CLAUDE" ] || SERVICE_PATH="$(dirname "$CLAUDE"):$SERVICE_PATH"
start_service server "$ROOT/backend" "GARDEN_WEB_DIR=$ROOT/data/web
GARDEN_TAILSCALE_USER=$OWNER
GARDEN_ASSISTANT=on
GARDEN_CLAUDE_BIN=$CLAUDE
PYTHONUNBUFFERED=1" \
  "$(command -v uv)" run --frozen --group voice uvicorn --factory app.main:create_app \
  --host 127.0.0.1 --port $PORT --no-proxy-headers

for _ in $(seq 1 60); do
  curl -sf -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null && break
  sleep 0.5
done
node_tailscale serve --bg --https=$HTTPS_PORT "http://127.0.0.1:$PORT" >/dev/null
if [ "$(serve_state)" != ok ]; then
  node_tailscale serve --https=$HTTPS_PORT off
  echo "ARRÊT : adresse publique, retirée."; exit 1
fi

URL="https://$NAME"
FAILED=0
check() { # libellé, code attendu, arguments de curl
  local label="$1" expected="$2" code; shift 2
  code=$(curl -s -o /dev/null -m 40 -w '%{http_code}' "$@" || true)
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
