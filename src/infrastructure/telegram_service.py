import json
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Optional, Tuple

from src.domain.interfaces import ITelegramService


class TelegramService(ITelegramService):
    """Telegram Bot API client for sending a score PDF (stdlib only)."""

    API_ROOT = "https://api.telegram.org/bot"
    # Telegram's cloud Bot API caps uploads at 50 MB.
    MAX_DOCUMENT_BYTES = 50 * 1024 * 1024

    def __init__(self, opener: Optional[callable] = None):
        self._opener = opener or urllib.request.urlopen

    def send_document(self, token: str, chat_id: str, file_path: Path,
                      caption: str = "") -> None:
        path = Path(file_path)
        if not path.is_file():
            raise RuntimeError(f"PDF not found: {path}")

        size = path.stat().st_size
        if size > self.MAX_DOCUMENT_BYTES:
            raise RuntimeError(
                f"PDF is {size / 1024 / 1024:.1f} MB; Telegram allows 50 MB. "
                "Send it from the Telegram app instead.")

        fields = {"chat_id": chat_id}
        if caption:
            fields["caption"] = caption
        self._call(token, "sendDocument", fields, file_path=path)

    def send_message(self, token: str, chat_id: str, text: str) -> None:
        self._call(token, "sendMessage", {"chat_id": chat_id, "text": text})

    def detect_chat(self, token: str) -> Tuple[str, str]:
        """Return (chat_id, title) of the most recent chat that messaged the bot."""
        payload = self._call(token, "getUpdates", {"limit": "5"})
        for update in reversed(payload.get("result", [])):
            message = update.get("message") or update.get("channel_post") or {}
            chat = message.get("chat")
            if not chat:
                continue
            title = (chat.get("title") or chat.get("username")
                     or chat.get("first_name") or "")
            return str(chat["id"]), title
        raise RuntimeError(
            "No chat found yet. Open your bot in Telegram, press Start, "
            "then click Detect chat again.")

    def _call(self, token: str, method: str, fields: Optional[dict] = None,
              file_path: Optional[Path] = None) -> dict:
        token = (token or "").strip()
        if not token:
            raise RuntimeError("Telegram bot token is empty")

        fields = dict(fields or {})
        if file_path is not None:
            body, content_type = self._multipart(fields, file_path)
        else:
            body = urllib.parse.urlencode(fields).encode()
            content_type = "application/x-www-form-urlencoded"

        request = urllib.request.Request(
            f"{self.API_ROOT}{token}/{method}",
            data=body,
            headers={"Content-Type": content_type},
        )
        try:
            with self._opener(request, timeout=120) as response:
                raw = response.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(self._http_error_text(e)) from e
        except urllib.error.URLError as e:
            raise RuntimeError(f"Could not reach Telegram: {e.reason}") from e

        try:
            payload = json.loads(raw.decode("utf-8"))
        except ValueError as e:
            raise RuntimeError("Unexpected response from Telegram") from e

        if not payload.get("ok"):
            raise RuntimeError(
                payload.get("description", "Telegram rejected the request"))
        return payload

    @staticmethod
    def _http_error_text(error: urllib.error.HTTPError) -> str:
        try:
            payload = json.loads(error.read().decode("utf-8"))
            return payload.get("description") or f"Telegram error {error.code}"
        except Exception:
            return f"Telegram error {error.code}"

    @staticmethod
    def _multipart(fields: dict, file_path: Path) -> Tuple[bytes, str]:
        boundary = uuid.uuid4().hex
        parts = []
        for name, value in fields.items():
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n".encode("utf-8"))

        filename = file_path.name.replace('"', "_")
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="document"; '
            f'filename="{filename}"\r\n'
            'Content-Type: application/pdf\r\n\r\n'.encode("utf-8"))
        parts.append(file_path.read_bytes())
        parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
        return b"".join(parts), f"multipart/form-data; boundary={boundary}"
