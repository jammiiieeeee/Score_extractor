import io
import json
import urllib.error

import pytest

from src.infrastructure.telegram_service import TelegramService


class FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode()

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, payload=None, error=None):
        self.payload = payload or {"ok": True, "result": {}}
        self.error = error
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        if self.error:
            raise self.error
        return FakeResponse(self.payload)


def test_send_document_posts_multipart(tmp_path):
    pdf = tmp_path / "Sonata.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    opener = FakeOpener()
    service = TelegramService(opener=opener)

    service.send_document("TOKEN", "12345", pdf, caption="Sonata")

    request = opener.requests[0]
    assert request.full_url == "https://api.telegram.org/botTOKEN/sendDocument"
    assert request.get_header("Content-type").startswith("multipart/form-data")
    assert b'name="chat_id"' in request.data
    assert b"12345" in request.data
    assert b'name="caption"' in request.data
    assert b"Sonata" in request.data
    assert b'filename="Sonata.pdf"' in request.data
    assert b"%PDF-1.4 test" in request.data


def test_send_document_rejects_oversized_pdf(tmp_path):
    pdf = tmp_path / "big.pdf"
    pdf.write_bytes(b"x" * 10)
    opener = FakeOpener()
    service = TelegramService(opener=opener)
    service.MAX_DOCUMENT_BYTES = 5

    with pytest.raises(RuntimeError, match="50 MB"):
        service.send_document("TOKEN", "12345", pdf)

    assert opener.requests == []


def test_send_document_raises_telegram_description(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    opener = FakeOpener(
        {"ok": False, "description": "Bad Request: chat not found"})
    service = TelegramService(opener=opener)

    with pytest.raises(RuntimeError, match="chat not found"):
        service.send_document("TOKEN", "12345", pdf)


def test_http_error_uses_telegram_description(tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    error = urllib.error.HTTPError(
        "https://api.telegram.org", 400, "Bad Request", None,
        io.BytesIO(b'{"ok": false, "description": "Unauthorized"}'))
    service = TelegramService(opener=FakeOpener(error=error))

    with pytest.raises(RuntimeError, match="Unauthorized"):
        service.send_document("TOKEN", "12345", pdf)


def test_detect_chat_returns_most_recent_chat():
    opener = FakeOpener({"ok": True, "result": [
        {"message": {"chat": {"id": 111, "first_name": "Old"}}},
        {"message": {"chat": {"id": 222, "first_name": "New"}}},
    ]})
    service = TelegramService(opener=opener)

    chat_id, title = service.detect_chat("TOKEN")

    assert chat_id == "222"
    assert title == "New"


def test_detect_chat_without_messages_explains_start():
    service = TelegramService(opener=FakeOpener({"ok": True, "result": []}))

    with pytest.raises(RuntimeError, match="press Start"):
        service.detect_chat("TOKEN")
