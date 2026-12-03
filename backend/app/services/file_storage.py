"""Private Drive storage. No public URLs or permission grants are created."""
import io
import logging
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from googleapiclient.http import MediaIoBaseUpload, MediaIoBaseDownload

from app.core.config import settings
from app.services.google_drive_service import get_drive_service

logger = logging.getLogger(__name__)


class DriveStorage:
    provider = 'google_drive'
    def __init__(self, client=None):
        self.client = client

    def service(self):
        if self.client is None:
            self.client = get_drive_service()
        return self.client

    def verify_folder(self):
        if not settings.GOOGLE_DRIVE_FOLDER_ID:
            raise RuntimeError("GOOGLE_DRIVE_FOLDER_ID is not configured.")
        folder = self.service().files().get(
            fileId=settings.GOOGLE_DRIVE_FOLDER_ID,
            fields="id,mimeType,trashed,capabilities(canAddChildren),permissions(type)",
        ).execute()
        if folder.get("trashed") or folder.get("mimeType") != "application/vnd.google-apps.folder":
            raise RuntimeError("Configured Drive folder is unavailable.")
        if not folder.get("capabilities", {}).get("canAddChildren"):
            raise RuntimeError("Configured Drive folder is not writable.")
        if any(p.get("type") in ("anyone", "domain") for p in folder.get("permissions", [])):
            raise RuntimeError("Storage folder must not have public or domain-wide access.")
        return folder

    def upload(self, name, data, mime):
        self.verify_folder()
        return self.service().files().create(
            body={"name": name, "parents": [settings.GOOGLE_DRIVE_FOLDER_ID]},
            media_body=MediaIoBaseUpload(io.BytesIO(data), mimetype=mime, resumable=False),
            fields="id",
        ).execute()["id"]

    def download(self, file_id):
        output = io.BytesIO()
        downloader = MediaIoBaseDownload(output, self.service().files().get_media(fileId=file_id))
        done = False
        while not done:
            _, done = downloader.next_chunk()
            if output.tell() > settings.MAX_UPLOAD_BYTES:
                raise RuntimeError("Stored file exceeds size limit.")
        return output.getvalue()

    def delete(self, file_id):
        self.service().files().delete(fileId=file_id).execute()

    def list_files(self):
        self.verify_folder()
        files, page_token = [], None
        while True:
            result = self.service().files().list(
                q=f"'{settings.GOOGLE_DRIVE_FOLDER_ID}' in parents and trashed = false",
                fields="nextPageToken,files(id,name,mimeType,size)", pageToken=page_token,
            ).execute()
            files.extend(result.get("files", []))
            page_token = result.get("nextPageToken")
            if not page_token:
                return files


def get_storage():
    if settings.STORAGE_PROVIDER == 'local_demo':
        return LocalDemoStorage()
    if settings.STORAGE_PROVIDER != 'google_drive':
        raise HTTPException(503, 'Unknown document storage provider.')
    return DriveStorage()


class LocalDemoStorage:
    """Explicit offline rehearsal storage. Never selected automatically on Drive failure."""
    provider = 'local_demo'

    def path(self, file_id):
        name = str(UUID(str(file_id)))
        root = Path(settings.STORAGE_PATH).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root / name

    def upload(self, name, data, mime):
        with self.path(name).open('xb') as handle:
            handle.write(data)
        return name

    def download(self, file_id):
        path = self.path(file_id)
        if path.stat().st_size > settings.MAX_UPLOAD_BYTES:
            raise ValueError('File exceeds upload limit.')
        return path.read_bytes()

    def delete(self, file_id):
        self.path(file_id).unlink(missing_ok=True)


def storage_call(method, *args):
    try:
        return method(*args)
    except Exception:
        # Do not log provider exception text (may include file metadata or tokens).
        logger.error("Private storage operation failed")
        raise HTTPException(503, "Private document storage is unavailable.")
