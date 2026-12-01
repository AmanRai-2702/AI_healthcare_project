from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Google Drive access limited to files created or opened by this app.
SCOPES = ["https://www.googleapis.com/auth/drive.file"]

BACKEND_DIR = Path(__file__).resolve().parents[2]
SECRETS_DIR = BACKEND_DIR / "secrets"

CLIENT_SECRET_FILE = SECRETS_DIR / "google-oauth-client.json"
TOKEN_FILE = SECRETS_DIR / "google-drive-token.json"


def get_drive_service(*, interactive: bool = False):
    """Authenticate the user and return an authorized Google Drive client."""
    if not CLIENT_SECRET_FILE.exists():
        raise FileNotFoundError(
            f"OAuth credentials not found: {CLIENT_SECRET_FILE}"
        )

    credentials = None

    if TOKEN_FILE.exists():
        credentials = Credentials.from_authorized_user_file(
            str(TOKEN_FILE), SCOPES
        )

    if credentials and credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())

    if not credentials or not credentials.valid:
        if not interactive:
            raise RuntimeError("Drive authorization required. Run the setup command locally.")
        flow = InstalledAppFlow.from_client_secrets_file(
            str(CLIENT_SECRET_FILE), SCOPES
        )
        credentials = flow.run_local_server(port=0)

    TOKEN_FILE.write_text(credentials.to_json(), encoding="utf-8")

    return build("drive", "v3", credentials=credentials)


if __name__ == "__main__":
    get_drive_service(interactive=True)
    print("Google Drive authentication successful!")
