#!/usr/bin/env bash
# Garde une session Claude Code ouverte sur ce dossier, à piloter depuis l'appli Claude du téléphone.
#   scripts/claude-telephone.sh          démarre, et redémarre à chaque ouverture de session
#   scripts/claude-telephone.sh --off    arrête et retire
# Qui a accès à votre compte Claude peut alors demander des changements sur ce Mac.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/service.sh"
if [ "${1:-}" = "--off" ]; then remove_service claude; echo "Accès à Claude Code retiré."; exit 0; fi

for tool in claude uv node; do
  command -v $tool >/dev/null || { echo "Il manque $tool."; exit 1; }
done
# Vrai dossier de Node : celui de fnm est temporaire et disparaît au redémarrage.
SERVICE_PATH="$(dirname "$(command -v claude)"):$(dirname "$(command -v uv)"):$(dirname "$(readlink -f "$(command -v node)")"):/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
start_service claude "$ROOT" "" "$(command -v claude)" remote-control --name "Garden Builder"
sleep 8
if ! launchctl print "gui/$UID/$PREFIX.claude" | grep -q 'state = running'; then
  echo "Claude Code s'est arrêté. Journal : $LOGS/claude.log"; tail -5 "$LOGS/claude.log"; exit 1
fi
echo "Service lancé. Dans l'appli Claude du téléphone : Code → « Garden Builder »."
