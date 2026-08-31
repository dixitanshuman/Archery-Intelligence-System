"""Google Drive access.

Authorises once in a browser, then reuses a saved refresh token, so a scheduled
run needs nobody present.

Two credential files, both git-ignored and both in ``credentials/``:

* the **client secret** downloaded from Google Cloud Console - identifies the app
* the **token** written on first authorisation - identifies the account

Neither is ever printed. ``sync_drive.py --status`` reports only the account's
email, file names and counts.

This mirrors the Judo Intelligence System's Drive layer deliberately, so the two
projects can be operated by the same person without re-learning anything.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from utils.env import resolve_path

# Full Drive access. Narrower scopes are tempting but do not fit the job:
# `drive.file` only sees files this app created, so it cannot read result PDFs
# someone else uploaded, and moving a processed file into Complete is a write
# against a file we did not create.
SCOPES = ["https://www.googleapis.com/auth/drive"]

FOLDER_MIME = "application/vnd.google-apps.folder"

__all__ = ["DriveFile", "Drive", "DriveAuthError", "client_secret_path", "token_path"]


@dataclass(frozen=True)
class DriveFile:
    id: str
    name: str
    mime_type: str
    size: int | None
    modified: str | None

    @property
    def is_folder(self) -> bool:
        return self.mime_type == FOLDER_MIME


def client_secret_path() -> Path:
    return resolve_path(
        "GOOGLE_OAUTH_CLIENT_SECRET_FILE", "credentials/google_client_secret.json"
    )


def token_path() -> Path:
    return resolve_path("GOOGLE_TOKEN_FILE", "credentials/google_token.json")


class DriveAuthError(RuntimeError):
    """Raised with a fix, not just a cause."""


def get_credentials(*, interactive: bool = True) -> Credentials:
    """Load saved credentials, refreshing or re-authorising as needed."""
    token = token_path()
    creds: Credentials | None = None

    if token.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token), SCOPES)
        except ValueError as exc:
            raise DriveAuthError(
                f"{token} is not a valid token file ({exc}).\n"
                f"       Delete it and run again to authorise afresh."
            ) from exc

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            token.write_text(creds.to_json(), encoding="utf-8")
            return creds
        except Exception:  # noqa: BLE001 - fall through to a fresh authorisation
            creds = None

    if not interactive:
        raise DriveAuthError(
            "No usable Drive token and this run cannot open a browser.\n"
            "       Run 'python sync_drive.py --status' once, interactively, "
            "to authorise."
        )

    secret = client_secret_path()
    if not secret.exists():
        raise DriveAuthError(
            f"OAuth client secret not found at {secret}\n"
            f"       Download it from Google Cloud Console -> Credentials and "
            f"save it there.\n"
            f"       Do NOT paste its contents into a chat."
        )

    flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    token.parent.mkdir(parents=True, exist_ok=True)
    token.write_text(creds.to_json(), encoding="utf-8")
    try:  # best effort on Windows, which lacks the chmod semantics for this
        token.chmod(0o600)
    except OSError:
        pass
    return creds


class Drive:
    """A thin wrapper over the Drive v3 API, holding one authorised session."""

    def __init__(self, *, interactive: bool = True) -> None:
        self._service = build(
            "drive",
            "v3",
            credentials=get_credentials(interactive=interactive),
            cache_discovery=False,
        )

    # --- reading ----------------------------------------------------------

    def about(self) -> dict:
        """Which account this session is acting as."""
        return (
            self._service.about()
            .get(fields="user(displayName,emailAddress)")
            .execute()
        )

    def get(self, file_id: str) -> DriveFile:
        data = (
            self._service.files()
            .get(
                fileId=file_id,
                fields="id,name,mimeType,size,modifiedTime",
                supportsAllDrives=True,
            )
            .execute()
        )
        return _to_file(data)

    def list_folder(self, folder_id: str, *, page_size: int = 200) -> list[DriveFile]:
        """Everything directly inside a folder, trashed items excluded."""
        out: list[DriveFile] = []
        token: str | None = None
        while True:
            response = (
                self._service.files()
                .list(
                    q=f"'{folder_id}' in parents and trashed = false",
                    fields="nextPageToken, files(id,name,mimeType,size,modifiedTime)",
                    pageSize=page_size,
                    pageToken=token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute()
            )
            out.extend(_to_file(f) for f in response.get("files", []))
            token = response.get("nextPageToken")
            if not token:
                return out

    def download(self, file_id: str, destination: Path) -> Path:
        """Fetch a binary file - a result PDF, in our case - to disk."""
        destination.parent.mkdir(parents=True, exist_ok=True)
        request = self._service.files().get_media(
            fileId=file_id, supportsAllDrives=True
        )
        with io.FileIO(destination, "wb") as handle:
            downloader = MediaIoBaseDownload(handle, request)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        return destination

    # --- writing ----------------------------------------------------------

    def ensure_folder(self, name: str, parent_id: str | None = None) -> str:
        """Folder id for *name*, creating it only if it is not already there."""
        escaped = name.replace("'", "\\'")
        clauses = [
            f"mimeType = '{FOLDER_MIME}'",
            f"name = '{escaped}'",
            "trashed = false",
        ]
        if parent_id:
            clauses.append(f"'{parent_id}' in parents")
        found = (
            self._service.files()
            .list(
                q=" and ".join(clauses),
                fields="files(id,name)",
                pageSize=2,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
            .get("files", [])
        )
        if found:
            return found[0]["id"]

        body: dict = {"name": name, "mimeType": FOLDER_MIME}
        if parent_id:
            body["parents"] = [parent_id]
        return (
            self._service.files()
            .create(body=body, fields="id", supportsAllDrives=True)
            .execute()["id"]
        )

    def upload(
        self, path: Path, parent_id: str, mime_type: str = "application/octet-stream"
    ) -> str:
        media = MediaFileUpload(str(path), mimetype=mime_type, resumable=False)
        return (
            self._service.files()
            .create(
                body={"name": path.name, "parents": [parent_id]},
                media_body=media,
                fields="id",
                supportsAllDrives=True,
            )
            .execute()["id"]
        )

    def move(self, file_id: str, to_folder_id: str) -> None:
        """Re-parent a file - how a processed PDF leaves the incoming folder.

        The file is moved, never deleted: the source document is the only
        primary record of a competition, and everything downstream is derived.
        """
        current = (
            self._service.files()
            .get(fileId=file_id, fields="parents", supportsAllDrives=True)
            .execute()
        )
        self._service.files().update(
            fileId=file_id,
            addParents=to_folder_id,
            removeParents=",".join(current.get("parents", [])),
            fields="id,parents",
            supportsAllDrives=True,
        ).execute()


def _to_file(data: dict) -> DriveFile:
    size = data.get("size")
    return DriveFile(
        id=data["id"],
        name=data.get("name", ""),
        mime_type=data.get("mimeType", ""),
        size=int(size) if size is not None else None,
        modified=data.get("modifiedTime"),
    )
