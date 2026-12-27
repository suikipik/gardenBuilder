# Fonctions communes aux scripts du téléphone (à charger avec `source`).
AGENTS="$HOME/Library/LaunchAgents"
LOGS="$HOME/Library/Logs/garden-builder"
PREFIX="com.suikipik.gardenbuilder"

xml() { printf '%s' "$1" | sed 's/&/\&amp;/g; s/</\&lt;/g; s/>/\&gt;/g'; }

stop_service() { # nom court
  launchctl bootout "gui/$UID/$PREFIX.$1" 2>/dev/null || true
  # L'arrêt est asynchrone : recharger trop tôt échoue.
  for _ in $(seq 1 100); do
    launchctl print "gui/$UID/$PREFIX.$1" >/dev/null 2>&1 || return 0
    sleep 0.2
  done
  echo "Le service $1 ne s'arrête pas."; return 1
}

start_service() { # nom court, dossier, variables « NOM=valeur » (une par ligne), programme et arguments
  local name="$1" dir="$2" variables="$3" plist="$AGENTS/$PREFIX.$1.plist"; shift 3
  mkdir -p "$AGENTS" "$LOGS"; chmod 700 "$LOGS"
  {
    echo '<?xml version="1.0" encoding="UTF-8"?>'
    echo '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">'
    echo '<plist version="1.0"><dict>'
    echo "  <key>Label</key><string>$PREFIX.$name</string>"
    echo "  <key>WorkingDirectory</key><string>$(xml "$dir")</string>"
    echo '  <key>ProgramArguments</key><array>'
    # Le Mac reste éveillé tant qu'il est sur secteur.
    for word in /usr/bin/caffeinate -s "$@"; do echo "    <string>$(xml "$word")</string>"; done
    echo '  </array>'
    echo '  <key>EnvironmentVariables</key><dict>'
    echo "    <key>PATH</key><string>$(xml "$SERVICE_PATH")</string>"
    while IFS='=' read -r key value; do
      if [ -n "$key" ]; then echo "    <key>$key</key><string>$(xml "$value")</string>"; fi
    done <<< "$variables"
    echo '  </dict>'
    echo '  <key>RunAtLoad</key><true/><key>KeepAlive</key><true/>'
    echo '  <key>ThrottleInterval</key><integer>10</integer>'
    echo "  <key>StandardOutPath</key><string>$(xml "$LOGS")/$name.log</string>"
    echo "  <key>StandardErrorPath</key><string>$(xml "$LOGS")/$name.log</string>"
    echo '</dict></plist>'
  } > "$plist"
  chmod 600 "$plist"
  plutil -lint -s "$plist"
  stop_service "$name"
  launchctl bootstrap "gui/$UID" "$plist"
}

remove_service() { # nom court
  stop_service "$1"
  rm -f "${AGENTS:?}/${PREFIX:?}.${1:?}.plist"
}
