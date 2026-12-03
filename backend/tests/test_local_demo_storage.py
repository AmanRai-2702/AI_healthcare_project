from uuid import uuid4
import pytest
from app.core.config import settings
from app.services.file_storage import LocalDemoStorage, get_storage, DriveStorage


def test_local_storage_integrity_and_path_boundaries(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'STORAGE_PATH', str(tmp_path / 'uploads'))
    storage = LocalDemoStorage()
    name = str(uuid4())
    assert storage.upload(name, b'synthetic document', 'application/pdf') == name
    assert storage.download(name) == b'synthetic document'
    with pytest.raises(ValueError):
        storage.download('../outside')
    storage.delete(name)
    assert not storage.path(name).exists()


def test_drive_failure_never_implicitly_switches_storage(monkeypatch):
    monkeypatch.setattr(settings, 'STORAGE_PROVIDER', 'google_drive')
    assert isinstance(get_storage(), DriveStorage)
    monkeypatch.setattr(settings, 'STORAGE_PROVIDER', 'local_demo')
    assert isinstance(get_storage(), LocalDemoStorage)
