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


def asc_file(
    height,
    west: int = 699_950,
    south: int = 6_599_950,
    size: int = 100,
    cell_m: float = 1,
    corner: str = "corner",
) -> bytes:
    """Dalle fictive ; `height` donne l'altitude d'un point en Lambert-93."""
    offset = cell_m / 2 if corner == "corner" else 0
    header = [
        f"ncols {size}",
        f"nrows {size}",
        f"xll{corner} {west}",
        f"yll{corner} {south}",
        f"cellsize {cell_m}",
        "NODATA_value -99999.00",
    ]
    rows = [
        " ".join(
            f"{height(west + offset + i * cell_m, south + offset + j * cell_m):.3f}"
            for i in range(size)
        )
        for j in reversed(range(size))
    ]
    return "\n".join([*header, *rows, ""]).encode()
