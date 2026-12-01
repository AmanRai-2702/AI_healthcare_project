import io
import warnings
from pathlib import PurePosixPath

from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError

from app.core.config import settings

ALLOWED = {".pdf": "application/pdf", ".png": "image/png",
           ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def validate_file(name, mime, data):
    name = PurePosixPath((name or "").replace("\\", "/")).name
    name = "".join(c for c in name if c.isprintable() and c not in '\";')[:255]
    extension = PurePosixPath(name).suffix.lower()
    if not data:
        raise HTTPException(422, "Empty files are not allowed.")
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File exceeds the upload limit.")
    if extension not in ALLOWED or mime != ALLOWED[extension]:
        raise HTTPException(415, "Only PDF, PNG and JPEG files with matching content types are supported.")
    if extension == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise HTTPException(503, "PDF validation dependency is missing. Install backend requirements.")
    try:
        if extension == ".pdf":
            if not data.startswith(b"%PDF-"):
                raise ValueError("Invalid header")
            pdf = PdfReader(io.BytesIO(data), strict=True)
            if pdf.is_encrypted or not len(pdf.pages):
                raise ValueError("Encrypted or empty PDF")
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(data)) as image:
                    expected = "PNG" if extension == ".png" else "JPEG"
                    if image.format != expected:
                        raise ValueError("Format mismatch")
                    image.verify()
    except Exception:
        raise HTTPException(422, "File content is invalid, encrypted or too large to decode.")
    return name, ALLOWED[extension]
