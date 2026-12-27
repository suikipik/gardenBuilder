#!/usr/bin/env python3
"""Refuse de publier des données privées : le dépôt GitHub est public.

Lit seulement ce que les commits ajoutent (lignes, fichiers, messages), commit par commit : une
donnée retirée par un commit suivant resterait publiée dans l'historique.
  check_private.py             commits absents de origin/main, et modifications en cours
  check_private.py --pre-push  commits annoncés par Git au hook pre-push
Les valeurs trouvées ne sont jamais affichées. Compatible avec le Python 3.9 de macOS.
"""

import re
import subprocess
import sys

EMAIL = re.compile(r"[\w.%+-]+@(?:[\w-]+\.)+[A-Za-z]{2,}")
PUBLIC_EMAIL = re.compile(r"noreply@|@users\.noreply\.github\.com$|^git@|@example\.", re.I)
DECIMAL = re.compile(r"(?<![\w.])-?\d{1,3}\.\d{4,}(?!\w)")
NAMED_POSITION = re.compile(
    r"\b(?:lat|lon|lng|latitude|longitude)(?:_deg)?\b[\"']?\s*[:=]\s*-?\d{1,3}\.\d{3,}", re.I
)
PATTERNS = {
    "adresse Tailscale": re.compile(r"\btail[0-9a-z]+\.ts\.net\b"),
    "clé ou jeton": re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY|\bsk-ant-[\w-]{10,}|\bgh[pousr]_\w{20,}"
        r"|\bgithub_pat_\w{20,}|\btskey-[\w-]{10,}|\bAKIA[0-9A-Z]{16}\b"
    ),
    "position GPS": NAMED_POSITION,
}
PRIVATE_FILE = re.compile(
    r"^data/|(^|/)\.env(?!\.example$)(\.|$)"
    r"|\.(heic|heif|gpx|kml|kmz|geojson|sqlite3?|db|m4a|mp3|wav|ogg|webm|mp4|mov)$",
    re.I,
)
IMAGE = re.compile(r"\.(jpe?g|png|webp|tiff?)$", re.I)


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, stdout=subprocess.PIPE).stdout


def text(*args: str) -> str:
    return git(*args).decode("utf-8", "replace")


def findings_in(line: str) -> list[str]:
    found = [label for label, pattern in PATTERNS.items() if pattern.search(line)]
    if any(not PUBLIC_EMAIL.search(email) for email in EMAIL.findall(line)):
        found.append("adresse e-mail")
    # Latitude puis longitude, en France métropolitaine.
    numbers = [float(number) for number in DECIMAL.findall(line)]
    if any(
        41 <= numbers[i] <= 51.5 and -5.5 <= numbers[i + 1] <= 10 for i in range(len(numbers) - 1)
    ):
        found.append("position GPS")
    return sorted(set(found))


def scan_diff(name: str, diff: str) -> list[str]:
    problems, path, number, in_hunk = [], "", 0, False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            in_hunk = False
        elif not in_hunk and line.startswith("+++ "):
            path = line[4:].removeprefix("b/").rstrip("\t")
        elif match := re.match(r"@@ -\S+ \+(\d+)", line):
            in_hunk, number = True, int(match[1])
        elif in_hunk and line.startswith("+"):
            problems += [f"{name} {path}:{number} : {what}" for what in findings_in(line[1:])]
            number += 1
    return problems


def scan_files(name: str, listing: bytes, revision: str) -> list[str]:
    problems = []
    for raw in filter(None, listing.split(b"\0")):
        path = raw.decode("utf-8", "replace")
        if PRIVATE_FILE.search(path):
            problems.append(f"{name} {path} : type de fichier privé")
        elif IMAGE.search(path):
            content = git("show", f"{revision}:{path}")
            tiff = path.lower().endswith(("tif", "tiff"))
            if tiff or b"Exif\0\0" in content or b"eXIf" in content:
                problems.append(f"{name} {path} : image avec métadonnées (position possible)")
    return problems


DIFF = ("--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "-U0")
NAMES = ("--name-only", "-z", "--no-renames", "--diff-filter=d")


def scan_commit(commit: str) -> list[str]:
    name = commit[:7]
    message = text("show", "-s", "--format=%B", commit)
    problems = [f"{name} message du commit : {what}" for what in findings_in_lines(message)]
    problems += scan_diff(name, text("show", "-m", "--format=", *DIFF, commit))
    return problems + scan_files(name, git("show", "-m", "--format=", *NAMES, commit), commit)


def findings_in_lines(content: str) -> list[str]:
    return sorted({what for line in content.splitlines() for what in findings_in(line)})


def commits(*revisions: str) -> list[str]:
    return text("rev-list", "--reverse", *revisions).split()


def main() -> int:
    if "--pre-push" in sys.argv:
        found = []
        for line in sys.stdin:
            _, local, _, _ = line.split()
            if set(local) != {"0"}:
                found += commits(local, "--not", "--remotes=origin")
        found = list(dict.fromkeys(found))
        problems = []
    else:
        found = commits("origin/main..HEAD")
        problems = scan_diff("en cours", text("diff", *DIFF, "HEAD"))
        # `:chemin` désigne la version ajoutée à l'index.
        problems += scan_files("en cours", git("diff", "--cached", *NAMES, "HEAD"), "")
    for commit in found:
        problems += scan_commit(commit)
    if not problems:
        print(f"Données privées : rien trouvé dans {len(found)} commit(s).")
        return 0
    print("REFUSÉ : données privées possibles, or le dépôt est public.", file=sys.stderr)
    for problem in dict.fromkeys(problems):
        print(f"  - {problem}", file=sys.stderr)
    print(
        "Retirez-les des commits eux-mêmes : un commit de plus ne suffit pas.\n"
        "Claude : ne contourne pas ce contrôle (--no-verify, règle assouplie) ; préviens "
        "l'utilisateur.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
