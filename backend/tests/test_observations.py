import json
from io import BytesIO
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.transcription import TranscriptionWorker, clean_text
from tests.helpers import image_bytes
from tools.observations import main as run_tool

POSITION = {
    "latitude_deg": 46.51234,
    "longitude_deg": 3.05678,
    "accuracy_m": 4.2,
    "measured_at": "2026-12-27T10:00:00Z",
}
MEMO = ("memo", b"son", "audio/webm;codecs=opus")


def send(client, project_id, key=None, photos=(), audio=None, **fields):
    files = [("photos", ("photo.jpg", content, "image/jpeg")) for content in photos]
    if audio:
        files.append(("audio", audio))
    definition = {"schema_version": "1.0", "captured_at": "2026-12-27T10:00:00Z", **fields}
    return client.put(
        f"/api/projects/{project_id}/observations/{key or uuid4()}",
        data={"observation": json.dumps(definition)},
        files=files or None,
    )


def geotagged_photo() -> bytes:
    image, exif, buffer = Image.new("RGB", (4000, 1000), "green"), Image.Exif(), BytesIO()
    exif[0x0112] = 6
    exif.get_ifd(0x8825)[1] = "N"
    exif.get_ifd(0x8825)[2] = (46.0, 30.0, 44.0)
    image.save(buffer, "JPEG", exif=exif)
    return buffer.getvalue()


def test_observation_is_kept_without_touching_the_garden(client, project_id, tmp_path):
    before = client.get(f"/api/projects/{project_id}").json()
    sent = send(
        client,
        project_id,
        photos=[image_bytes("JPEG"), image_bytes()],
        audio=MEMO,
        note="  Saule au bord de la mare ",
        position=POSITION,
    )
    assert sent.status_code == 200
    saved = sent.json()
    assert saved["note"] == "Saule au bord de la mare"
    assert saved["position"] == POSITION
    assert saved["transcript"]["status"] == "pending"
    assert client.get(f"/api/projects/{project_id}").json() == before

    # Retrouvé après un redémarrage.
    again = TestClient(create_app(tmp_path))
    base = f"/api/projects/{project_id}/observations"
    assert again.get(base).json() == [saved]
    url = f"{base}/{saved['observation_id']}"
    assert again.get(f"{url}/photos/{saved['photos'][1]['id']}").status_code == 200
    audio = again.get(f"{url}/audio")
    assert (audio.content, audio.headers["content-type"]) == (b"son", "audio/webm")


def test_photo_loses_its_gps_position(client, project_id):
    saved = send(client, project_id, photos=[geotagged_photo()]).json()
    url = f"/api/projects/{project_id}/observations/{saved['observation_id']}"
    with Image.open(
        BytesIO(client.get(f"{url}/photos/{saved['photos'][0]['id']}").content)
    ) as kept:
        assert not kept.getexif()
        # Redressée, puis réduite.
        assert kept.size == (640, 2560)


def test_sending_twice_keeps_one_observation(client, project_id):
    key = uuid4()
    first = send(client, project_id, key, photos=[image_bytes()], note="Un")
    second = send(client, project_id, key, photos=[image_bytes()], note="Un")
    assert first.json() == second.json()
    assert len(client.get(f"/api/projects/{project_id}/observations").json()) == 1

    other = client.post("/api/projects", json={"name": "Autre"}).json()["id"]
    assert send(client, other, key, note="Un").status_code == 409


def test_most_recent_on_site_comes_first(client, project_id):
    send(client, project_id, note="tôt", captured_at="2026-12-27T11:00:00+01:00")
    send(client, project_id, note="tard", captured_at="2026-12-27T10:30:00Z")
    send(client, project_id, note="plus tard", captured_at="2026-12-27T11:30:00Z")
    notes = [o["note"] for o in client.get(f"/api/projects/{project_id}/observations").json()]
    assert notes == ["plus tard", "tard", "tôt"]


@pytest.mark.parametrize(
    ("content", "status"),
    [
        ({}, 409),
        ({"note": "   "}, 409),
        ({"photos": [b"pas une image"]}, 422),
        ({"photos": [image_bytes()] * 13}, 422),
        ({"audio": ("memo", b"", "audio/webm")}, 422),
        ({"audio": ("memo", b"x", "text/html")}, 422),
        ({"note": "x", "position": {**POSITION, "latitude_deg": 91}}, 422),
        ({"note": "x", "captured_at": "2026-12-27T10:00:00"}, 422),
    ],
)
def test_invalid_observation_is_refused(client, project_id, tmp_path, content, status):
    assert send(client, project_id, **content).status_code == status
    assert client.get(f"/api/projects/{project_id}/observations").json() == []
    assert not list(tmp_path.glob("observations/*"))


def test_unknown_items_and_deletion(client, project_id, tmp_path):
    assert send(client, "inconnu", note="x").status_code == 404
    assert client.get("/api/projects/inconnu/observations").status_code == 404
    saved = send(client, project_id, photos=[image_bytes()]).json()
    url = f"/api/projects/{project_id}/observations/{saved['observation_id']}"
    assert client.get(f"{url}/photos/inconnue").status_code == 404
    assert client.get(f"{url}/audio").status_code == 404
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert not list(tmp_path.glob("observations/*"))


def test_memos_are_transcribed_and_a_failure_does_not_block(client, project_id):
    observations = client.app.state.observations
    bad = send(client, project_id, audio=("memo", b"illisible", "audio/webm")).json()
    good = send(client, project_id, audio=MEMO).json()

    def transcribe(path):
        if path.read_bytes() == b"illisible":
            raise ValueError("son illisible")
        return "Deux aulnes"

    TranscriptionWorker(observations, lambda: transcribe).run_pending()
    transcripts = {
        o["observation_id"]: o["transcript"]
        for o in client.get(f"/api/projects/{project_id}/observations").json()
    }
    assert transcripts[good["observation_id"]]["text"] == "Deux aulnes"
    assert transcripts[bad["observation_id"]]["status"] == "failed"

    # Un nouveau démarrage retente l'échec.
    TranscriptionWorker(observations, lambda: lambda _: "Un chêne").run_pending()
    assert observations.get(project_id, bad["observation_id"]).transcript.text == "Un chêne"


def test_invented_subtitles_are_dropped():
    assert clean_text(" Sous-titres réalisés par la communauté d'Amara.org ") == ""
    assert clean_text("Sous-titrage ST' 501") == ""
    assert clean_text("Sous le saule,\n deux joncs.") == "Sous le saule, deux joncs."


def test_tool_lists_without_gps_and_marks_as_done(
    client, project_id, tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("GARDEN_DATA_DIR", str(tmp_path))
    saved = send(
        client, project_id, photos=[image_bytes()], note="Roncier", position=POSITION
    ).json()
    run_tool([])
    shown = capsys.readouterr().out
    assert "Roncier" in shown and f"{saved['photos'][0]['id']}.jpg" in shown and "± 4 m" in shown
    assert "46.5" not in shown and "3.05" not in shown

    run_tool(["--done", saved["observation_id"]])
    capsys.readouterr()
    run_tool([])
    assert "Aucun relevé à traiter" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        run_tool(["--done", "inconnu"])


def test_compiled_interface_is_served(tmp_path, monkeypatch):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<title>Garden Builder</title>")
    monkeypatch.setenv("GARDEN_WEB_DIR", str(web))
    client = TestClient(create_app(tmp_path / "data"))
    assert "Garden Builder" in client.get("/").text
    assert client.get("/api/health").json()["status"] == "ok"
