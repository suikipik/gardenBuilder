from copy import deepcopy
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import photos
from app.main import create_app

PLAN = {
    "calibration": {
        "point_a_px": [80, 540],
        "point_b_px": [720, 540],
        "distance_m": 8,
        "origin_px": [80, 540],
    },
    "parcel": {
        "schema_version": "1.0",
        "units": "m",
        "north_angle_deg": 30,
        "boundary": [[0, 0], [8, 0], [8, 6], [0, 6]],
        "zones": [{"id": "zone-1", "type": "lawn", "polygon": [[0, 0], [4, 0], [4, 3], [0, 3]]}],
    },
}


def image_bytes(image_format: str = "PNG", orientation: int | None = None) -> bytes:
    image, buffer = Image.new("RGB", (40, 30), "green"), BytesIO()
    exif = Image.Exif()
    if orientation:
        exif[0x0112] = orientation
    image.save(buffer, image_format, exif=exif)
    return buffer.getvalue()


def upload(client: TestClient, project_id: str, content: bytes):
    return client.put(f"/api/projects/{project_id}/photo", files={"file": ("photo", content)})


@pytest.fixture
def project_id(client: TestClient) -> str:
    return client.post("/api/projects", json={"name": "Mon jardin"}).json()["id"]


@pytest.fixture
def photo_project_id(client: TestClient, project_id: str) -> str:
    assert upload(client, project_id, image_bytes()).status_code == 200
    return project_id


def test_create_and_list_projects(client: TestClient) -> None:
    response = client.post("/api/projects", json={"name": "  Mon jardin "})

    assert response.status_code == 201
    assert response.json()["name"] == "Mon jardin"
    assert [p["id"] for p in client.get("/api/projects").json()] == [response.json()["id"]]


def test_blank_name_is_rejected(client: TestClient) -> None:
    assert client.post("/api/projects", json={"name": "  "}).status_code == 422


def test_unknown_project(client: TestClient) -> None:
    assert client.get("/api/projects/nope").status_code == 404
    assert upload(client, "nope", image_bytes()).status_code == 404
    assert client.put("/api/projects/nope/plan", json=PLAN).status_code == 404


@pytest.mark.parametrize(
    ("image_format", "media_type"),
    [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")],
)
def test_photo_round_trip(
    client: TestClient, project_id: str, image_format: str, media_type: str
) -> None:
    content = image_bytes(image_format)
    photo = upload(client, project_id, content).json()["photo"]
    response = client.get(f"/api/projects/{project_id}/photo")

    assert (photo["width_px"], photo["height_px"]) == (40, 30)
    assert response.content == content
    assert response.headers["content-type"] == media_type


def test_photo_size_follows_exif_orientation(client: TestClient, project_id: str) -> None:
    photo = upload(client, project_id, image_bytes("JPEG", orientation=6)).json()["photo"]

    assert (photo["width_px"], photo["height_px"]) == (30, 40)


@pytest.mark.parametrize("content", [b"", b"not an image", b"<svg/>", image_bytes()[:60]])
def test_invalid_photo_is_rejected(client: TestClient, project_id: str, content: bytes) -> None:
    assert upload(client, project_id, content).status_code == 422
    assert client.get(f"/api/projects/{project_id}").json()["photo"] is None


def test_oversized_photo_is_rejected(
    client: TestClient, project_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(photos, "MAX_PHOTO_BYTES", 10)

    assert upload(client, project_id, image_bytes()).status_code == 422


def test_replacing_photo_removes_previous_file(
    client: TestClient, photo_project_id: str, tmp_path: Path
) -> None:
    assert upload(client, photo_project_id, image_bytes("JPEG")).status_code == 200
    assert len(list((tmp_path / "photos").iterdir())) == 1


def test_photo_is_locked_once_plan_exists(
    client: TestClient, photo_project_id: str, tmp_path: Path
) -> None:
    client.put(f"/api/projects/{photo_project_id}/plan", json=PLAN)

    assert upload(client, photo_project_id, image_bytes("JPEG")).status_code == 409
    photo = client.get(f"/api/projects/{photo_project_id}/photo")
    assert photo.headers["content-type"] == "image/png"
    assert len(list((tmp_path / "photos").iterdir())) == 1


def test_plan_requires_photo(client: TestClient, project_id: str) -> None:
    assert client.put(f"/api/projects/{project_id}/plan", json=PLAN).status_code == 409


def test_plan_survives_restart(client: TestClient, photo_project_id: str, tmp_path: Path) -> None:
    saved = client.put(f"/api/projects/{photo_project_id}/plan", json=PLAN).json()
    reopened = TestClient(create_app(tmp_path))

    assert reopened.get(f"/api/projects/{photo_project_id}").json() == saved
    assert reopened.get(f"/api/projects/{photo_project_id}/photo").content == image_bytes()
    assert saved["revision"] == 3
    assert saved["plan"]["parcel"].pop("parcel_id") == f"parcel-{photo_project_id}"
    assert saved["plan"] == PLAN


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("parcel", "boundary"), [[0, 0], [8, 0]]),
        (("parcel", "boundary"), [[0, 0], [4, 0], [8, 0]]),
        (("parcel", "boundary"), [[0, 0], [8, 6], [8, 0], [0, 6]]),
        (("parcel", "north_angle_deg"), 360),
        (("parcel", "units"), "cm"),
        (("parcel", "schema_version"), "2.0"),
        (("parcel", "zones"), PLAN["parcel"]["zones"] * 2),
        (
            ("parcel", "zones"),
            [{"id": "z", "type": "bed", "polygon": [[20, 20], [21, 20], [21, 21]]}],
        ),
        (("calibration", "distance_m"), 0),
        (("calibration", "point_b_px"), [80, 540]),
    ],
)
def test_invalid_plan_is_rejected(
    client: TestClient, photo_project_id: str, path: tuple[str, str], value: object
) -> None:
    plan = deepcopy(PLAN)
    plan[path[0]][path[1]] = value

    assert client.put(f"/api/projects/{photo_project_id}/plan", json=plan).status_code == 422
    assert client.get(f"/api/projects/{photo_project_id}").json()["plan"] is None
