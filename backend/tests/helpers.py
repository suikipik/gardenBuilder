from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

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
        "watercourses": [{"id": "stream-1", "path": [[0, 1], [8, 2]], "width_m": 0.8}],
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
