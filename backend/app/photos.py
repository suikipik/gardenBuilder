"""Validation des photos importées."""

from io import BytesIO
from uuid import uuid4

from PIL import Image, ImageOps

from app.models import Photo

MAX_PHOTO_BYTES = 25 * 1024 * 1024


class InvalidPhotoError(Exception):
    pass


def inspect_photo(content: bytes) -> Photo:
    if len(content) > MAX_PHOTO_BYTES:
        raise InvalidPhotoError("La photo dépasse 25 Mo.")
    try:
        with Image.open(BytesIO(content), formats=["JPEG", "PNG", "WEBP"]) as image:
            media_type = Image.MIME[image.format]
            # Dimensions telles qu'affichées par le navigateur, orientation EXIF comprise.
            width, height = ImageOps.exif_transpose(image).size
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise InvalidPhotoError("Photo illisible. Formats acceptés : JPEG, PNG, WebP.") from error
    return Photo(id=str(uuid4()), media_type=media_type, width_px=width, height_px=height)
