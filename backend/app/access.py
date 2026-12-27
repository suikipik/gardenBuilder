"""Qui peut appeler l'API : le Mac lui-même, et le compte Tailscale de l'utilisateur.

Le serveur n'écoute que sur 127.0.0.1. Hors du Mac, on ne l'atteint que par `tailscale serve`, qui
ajoute l'identité de l'appelant et efface celle qu'un client aurait inventée.
"""

from collections.abc import Mapping
from urllib.parse import urlsplit

_USER_HEADER = "tailscale-user-login"
_RELAY_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto")
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
_READ_METHODS = ("GET", "HEAD", "OPTIONS")


def _host_name(host: str) -> str | None:
    try:
        return urlsplit(f"//{host}").hostname
    except ValueError:
        return None


def refusal(method: str, headers: Mapping[str, str], remote_user: str | None) -> str | None:
    """Raison du refus, ou None. Les noms d'en-têtes sont en minuscules."""
    host = _host_name(headers.get("host", ""))
    relayed = any(name in _RELAY_HEADERS or name.startswith("tailscale-") for name in headers) or (
        host or ""
    ).rstrip(".").endswith(".ts.net")
    if relayed and (not remote_user or headers.get(_USER_HEADER) != remote_user):
        return "Accès refusé : ce compte Tailscale n'est pas autorisé."
    # Un site malveillant peut faire pointer son propre nom vers 127.0.0.1.
    if not relayed and host not in _LOCAL_HOSTS:
        return "Accès refusé : nom de serveur inconnu."
    # Une page d'un autre site, ouverte dans le même navigateur, ne doit rien pouvoir modifier.
    origin = headers.get("origin")
    if method not in _READ_METHODS and origin is not None:
        if host is None or _host_name(origin.partition("://")[2]) != host:
            return "Accès refusé : la demande vient d'un autre site."
    return None
