#!/bin/bash
# Met en service une branche préparée et vérifiée par l'assistant de l'application.
#   scripts/deployer.sh BRANCHE DOSSIER_DE_LA_BRANCHE FICHIER_DE_RÉSULTAT
# En cas d'échec, la version précédente est remise en service.
# Une fois en service, main est poussée sur GitHub (dépôt public). Un envoi raté n'annule pas le déploiement.
set -uo pipefail
cd "$(dirname "$0")/.."
BRANCH="$1"; WORKTREE="$2"; RESULT="$3"

finish() { # true ou false, message
  python3 -c '
import json, os, sys
path, ok, message = sys.argv[1:]
with open(path + ".tmp", "w") as file:
    json.dump({"ok": ok == "true", "message": message}, file, ensure_ascii=False)
os.replace(path + ".tmp", path)' "$RESULT" "$1" "$2"
  exit 0
}

[ "$(git branch --show-current)" = main ] || finish false "le dossier principal n'est pas sur la branche main."
[ -z "$(git status --porcelain)" ] || finish false "le dossier principal contient des changements non commités."
BEFORE="$(git rev-parse HEAD)"
git merge --ff-only "$BRANCH" || finish false "main a changé entre-temps. Abandonnez, puis redemandez l'implémentation."

if "${DEPLOY_COMMAND:-scripts/telephone.sh}"; then
  git worktree remove --force "$WORKTREE" && git branch -d "$BRANCH"
  if GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=10" \
    git push origin main; then
    finish true "Poussé sur GitHub."
  fi
  finish true "Mais l'envoi sur GitHub a échoué : voir deploy.log. Le prochain déploiement réessaiera."
fi
# --keep refuse d'écraser un fichier modifié pendant le déploiement.
git reset --keep "$BEFORE" && "${DEPLOY_COMMAND:-scripts/telephone.sh}" \
  && finish false "la nouvelle version ne démarre pas, la précédente est de nouveau en service."
finish false "échec, et le retour à la version précédente a échoué aussi. Intervenez sur le Mac."
