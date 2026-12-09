"""Decode photos sent by the browser (data URLs). Held in memory only for the request."""
import base64
import binascii
import re

MAX_IMAGES = 6
MAX_BYTES_EACH = 6 * 1024 * 1024
MAX_BYTES_TOTAL = 15 * 1024 * 1024
OK_MIME = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}


class UploadError(ValueError):
    pass


def decode_images(items) -> list:
    if not items:
        return []
    if not isinstance(items, list) or len(items) > MAX_IMAGES:
        raise UploadError(f"Please use up to {MAX_IMAGES} photos at a time.")
    out, total = [], 0
    for it in items:
        m = re.match(r"^data:([\w.+/-]+);base64,(.*)$", it if isinstance(it, str) else "", re.S)
        if not m or m.group(1).lower() not in OK_MIME:
            raise UploadError("One of the photos isn’t a supported image. Please use a photo (JPEG, PNG or HEIC).")
        try:
            data = base64.b64decode(m.group(2), validate=False)
        except (binascii.Error, ValueError):
            raise UploadError("One of the photos couldn’t be read. Please remove it and add it again.")
        if len(data) > MAX_BYTES_EACH:
            raise UploadError("One of the photos is too large. Please use a smaller photo.")
        total += len(data)
        out.append((m.group(1).lower(), data))
    if total > MAX_BYTES_TOTAL:
        raise UploadError("The photos are too large together. Please remove one and try again.")
    return out
