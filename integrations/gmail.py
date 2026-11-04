"""Sending mail as the operator's own Gmail account.

Modelled on :mod:`integrations.google_drive`, and deliberately **not** sharing
its token.

*A separate token, with one scope.* Drive holds
``https://www.googleapis.com/auth/drive`` - full access to every file in the
account - because moving a processed PDF into Complete is a write against a file
this app did not create. Mail needs ``gmail.send`` and nothing more: not
``gmail.modify``, not ``mail.google.com``, and above all not read access. A
token that can send cannot read the inbox, and a token that can read Drive
cannot send. Widening either one to save a file would put both capabilities
behind a single revocation.

``gmail.send`` is also the narrowest scope Google offers for this: it creates
and sends a message and can do nothing else - no drafts left behind, no labels
changed, no thread read.

Two credential files, both git-ignored, both in ``credentials/``:

* the **client secret** from Google Cloud Console - shared with Drive, because
  it identifies the application rather than a permission;
* the **token** written on first authorisation - separate from Drive's, because
  it carries the scope.

Neither is ever printed. The account's own address is read back from the API
rather than configured, so a mail cannot be sent from an account the operator
did not authorise, and the address that will appear as the sender can be shown
before anything goes out.

**This module sends. It decides nothing.** Who receives what, and what the mail
says, belong to the caller - see `rita_reporter/mail.py`. Nothing here reads a
report or picks a recipient.
"""

from __future__ import annotations

import base64
import mimetypes
from dataclasses import dataclass, field
from email.message import EmailMessage
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from integrations.google_drive import client_secret_path
from utils.env import resolve_path
from utils.logger import get_logger
from utils.paths import long_path

logger = get_logger(__name__)

#: Send only. See the module docstring for why this is not `gmail.modify`.
SCOPES = ["https://www.googleapis.com/auth/gmail.send"]

#: Gmail's own ceiling on a message including its attachments. Base64 inflates
#: a file by about a third, so the check is applied to the encoded size.
MAX_MESSAGE_BYTES = 25 * 1024 * 1024

__all__ = ["Gmail", "GmailAuthError", "Message", "token_path"]


def token_path() -> Path:
    return resolve_path("GMAIL_TOKEN_FILE", "credentials/gmail_token.json")


class GmailAuthError(RuntimeError):
    """Raised with a fix, not just a cause."""


@dataclass(frozen=True)
class Message:
    """One mail, ready to send. Built by the caller, never by this module."""

    to: tuple[str, ...]
    subject: str
    body: str
    attachments: tuple[Path, ...] = ()
    cc: tuple[str, ...] = ()

    @property
    def recipients(self) -> tuple[str, ...]:
        return tuple(self.to) + tuple(self.cc)


def get_credentials(*, interactive: bool = True) -> Credentials:
    """Load saved credentials, refreshing or re-authorising as needed."""
    token = token_path()
    creds: Credentials | None = None

    if token.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token), SCOPES)
        except ValueError as exc:
            raise GmailAuthError(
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
        raise GmailAuthError(
            "No usable Gmail token and this run cannot open a browser.\n"
            "       Run 'python -m rita_reporter --check-mail' once, "
            "interactively, to authorise."
        )

    secret = client_secret_path()
    if not secret.exists():
        raise GmailAuthError(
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


def _attach(mail: EmailMessage, path: Path) -> None:
    """Attach one file, typed by its extension rather than guessed at."""
    guess, _encoding = mimetypes.guess_type(path.name)
    kind, _, subtype = (guess or "application/octet-stream").partition("/")
    mail.add_attachment(
        long_path(path).read_bytes(),
        maintype=kind,
        subtype=subtype or "octet-stream",
        filename=path.name,
    )


class Gmail:
    """A thin wrapper over Gmail v1, holding one authorised session."""

    def __init__(self, *, interactive: bool = True) -> None:
        self._creds = get_credentials(interactive=interactive)
        self._service = build("gmail", "v1", credentials=self._creds,
                              cache_discovery=False)
        self._address: str | None = None

    @property
    def address(self) -> str:
        """The authorised account's own address, read from the API.

        Asked rather than configured: this is the address recipients will see,
        and it should come from the credential that will actually send.
        """
        if self._address is None:
            profile = self._service.users().getProfile(userId="me").execute()
            self._address = str(profile.get("emailAddress") or "")
        return self._address

    def build(self, message: Message) -> EmailMessage:
        """The RFC 5322 message, so a caller can inspect it before sending."""
        mail = EmailMessage()
        mail["To"] = ", ".join(message.to)
        if message.cc:
            mail["Cc"] = ", ".join(message.cc)
        mail["From"] = self.address
        mail["Subject"] = message.subject
        mail.set_content(message.body)
        for path in message.attachments:
            _attach(mail, path)
        return mail

    def size_of(self, message: Message) -> int:
        """Encoded size in bytes, which is what Gmail's limit applies to."""
        return len(base64.urlsafe_b64encode(bytes(self.build(message))))

    def send(self, message: Message) -> str:
        """Send *message*; returns Gmail's id for it.

        Raises before contacting Google when the message is over the limit, so
        an oversized mail fails as a clear error rather than a 413 mid-send.
        """
        if not message.to:
            raise ValueError("a message needs at least one recipient")
        raw = base64.urlsafe_b64encode(bytes(self.build(message))).decode()
        if len(raw) > MAX_MESSAGE_BYTES:
            raise ValueError(
                f"message is {len(raw) / 1_048_576:.1f} MB encoded, over "
                f"Gmail's {MAX_MESSAGE_BYTES / 1_048_576:.0f} MB limit; "
                f"send fewer attachments or link to them instead"
            )
        sent = self._service.users().messages().send(
            userId="me", body={"raw": raw}).execute()
        identifier = str(sent.get("id") or "")
        logger.info(
            "Sent %r to %d recipient(s)", message.subject, len(message.recipients),
            extra={"event": "mail.sent", "recipients": len(message.recipients)},
        )
        return identifier
