"""Read-only integration preflight; never print secrets/provider error bodies."""
import sys
from pathlib import Path
import socket
socket.setdefaulttimeout(10)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from app.services.file_storage import DriveStorage
try:
    DriveStorage().verify_folder()
    print('Drive folder access: PASS')
except Exception as exc:
    print('Drive folder access: BLOCKED (' + type(exc).__name__ + ')')
    # Only display our own fixed configuration messages, never provider/token errors.
    if isinstance(exc, RuntimeError) and str(exc) in {
        'GOOGLE_DRIVE_FOLDER_ID is not configured.',
        'Configured Drive folder is unavailable.',
        'Configured Drive folder is not writable.',
        'Storage folder must not have public or domain-wide access.',
        'Drive authorization required. Run the setup command locally.',
    }:
        print('Reason:', str(exc))
    import traceback
    print('Failure location:', [(frame.name, frame.lineno) for frame in traceback.extract_tb(exc.__traceback__)][-8:])
