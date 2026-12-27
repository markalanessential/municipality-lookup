"""Decode photos and PDFs sent by the browser (data URLs). Held in memory only for the request."""
import base64
import binascii
import re

MAX_IMAGES = 6
MAX_BYTES_EACH = 6 * 1024 * 1024
MAX_BYTES_TOTAL = 15 * 1024 * 1024
OK_MIME = {"image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"}
OK_DOC_MIME = OK_MIME | {"application/pdf"}


class UploadError(ValueError):
    pass


def decode_uploads(
    items,
    *,
    allow_pdf: bool = False,
    max_files: int = MAX_IMAGES,
    max_bytes_each: int = MAX_BYTES_EACH,
    max_bytes_total: int = MAX_BYTES_TOTAL,
) -> list:
    if not items:
        return []
    kind_lbl = "files" if allow_pdf else "photos"
    if not isinstance(items, list) or len(items) > max_files:
        raise UploadError(f"Please use up to {max_files} {kind_lbl} at a time.")
    allowed = OK_DOC_MIME if allow_pdf else OK_MIME
    out, total = [], 0
    for it in items:
        m = re.match(r"^data:([\w.+/-]+);base64,(.*)$", it if isinstance(it, str) else "", re.S)
        if not m or m.group(1).lower() not in allowed:
            if allow_pdf:
                raise UploadError("One of the files isn’t a supported photo or PDF. Please use JPEG, PNG, HEIC, or PDF.")
            raise UploadError("One of the photos isn’t a supported image. Please use a photo (JPEG, PNG or HEIC).")
        try:
            data = base64.b64decode(m.group(2), validate=False)
        except (binascii.Error, ValueError):
            raise UploadError("One of the files couldn’t be read. Please remove it and add it again.")
        if len(data) > max_bytes_each:
            raise UploadError("One of the files is too large. Please use a smaller file.")
        total += len(data)
        out.append((m.group(1).lower(), data))
    if total > max_bytes_total:
        raise UploadError("The files are too large together. Please remove one and try again.")
    return out


def decode_images(items) -> list:
    return decode_uploads(items, allow_pdf=False)
