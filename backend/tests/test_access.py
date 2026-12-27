import pytest

from app.access import refusal

USER = "moi@example.com"
REMOTE = {"host": "mac.tailnet.ts.net:8443", "x-forwarded-for": "100.64.0.2"}


@pytest.mark.parametrize(
    ("headers", "user"),
    [
        (REMOTE, USER),
        ({**REMOTE, "tailscale-user-login": "autre@example.com"}, USER),
        ({**REMOTE, "tailscale-user-login": USER}, None),
        ({**REMOTE, "tailscale-user-login": ""}, ""),
        ({"host": "mac.tailnet.ts.net"}, USER),
        ({"host": "127.0.0.1:8742", "x-forwarded-for": "100.64.0.2"}, USER),
    ],
)
def test_remote_caller_must_be_the_owner(headers, user):
    assert "Tailscale" in refusal("GET", headers, user)


def test_owner_and_local_machine_are_accepted():
    own = {**REMOTE, "tailscale-user-login": USER, "origin": "https://mac.tailnet.ts.net:8443"}
    assert refusal("PUT", own, USER) is None
    assert refusal("PUT", {"host": "127.0.0.1:8000"}, None) is None
    local = {"host": "127.0.0.1:5173", "origin": "http://127.0.0.1:5173"}
    assert refusal("POST", local, None) is None


@pytest.mark.parametrize("origin", ["https://pirate.example", "null", "http://[mauvais"])
def test_another_site_cannot_modify_anything(origin):
    headers = {**REMOTE, "tailscale-user-login": USER, "origin": origin}
    assert "autre site" in refusal("POST", headers, USER)
    assert "autre site" in refusal("DELETE", {"host": "localhost:8742", "origin": origin}, None)
    assert refusal("GET", headers, USER) is None


def test_api_applies_the_rule(client):
    assert client.get("/api/health", headers=REMOTE).status_code == 403
    assert client.get("/api/health").status_code == 200
