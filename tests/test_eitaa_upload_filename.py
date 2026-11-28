import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import eitaa_client
from app.eitaa_document_delivery import (
    _UPLOAD_ENDPOINT,
    require_upload_acknowledgements,
    send_document,
    validate_upload_file,
)


class FakeMedia:
    def __init__(self, client):
        self.client = client
        self.observed = None

    async def send_file(self, peer, path, *, caption="", as_document=False):
        path = Path(path)
        self.observed = {
            "exists_during_upload": path.is_file(),
            "name": path.name,
            "content": path.read_bytes(),
            "caption": caption,
            "as_document": as_document,
        }
        base = {"file_id": 77, "file_part": 0, "bytes": b"a", "totalFileSize": 2, "peer": {"_": "inputPeerUser"}}
        await self.client.invoke("upload.saveFilePart", base, kind="upload")
        later = {**base, "file_part": 1}
        await self.client.invoke("upload.saveFilePart", later, kind="upload")
        await self.client.invoke("messages.sendMedia", {"peer": peer}, kind="client")
        return {"id": 123}


class FakeClient:
    def __init__(self):
        self.settings = SimpleNamespace(endpoint=None, layer=135, flags=32)
        self.calls = []
        self.media = FakeMedia(self)

    async def invoke(self, method, params=None, *, kind="client", token=None):
        self.calls.append({
            "method": method,
            "params": dict(params or {}),
            "kind": kind,
            "endpoint": self.settings.endpoint,
            "layer": self.settings.layer,
            "flags": self.settings.flags,
        })
        return True

    async def close(self):
        return None


class EitaaUploadWorkflowTests(unittest.TestCase):
    def test_pixelrepair_upload_profile_and_short_ascii_filename(self):
        client = FakeClient()
        payload = b"%PDF-1.7 test receipt"

        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "رسید تعمیرگاه با نام بسیار طولانی.pdf"
            original.write_bytes(payload)

            with (
                patch.object(eitaa_client, "_secret", side_effect=lambda key: {
                    "token": "test-token", "phone": "09123456789", "imei": "test-imei"
                }[key]),
                patch.object(eitaa_client, "_client", return_value=client),
                patch.object(eitaa_client, "_resolve_contact", new=lambda *args: asyncio.sleep(0, result=object())),
            ):
                result = send_document("09111111111", original, "متن همراه رسید", "مشتری")

        self.assertEqual(result["message_id"], "123")
        self.assertTrue(client.media.observed["exists_during_upload"])
        self.assertEqual(client.media.observed["name"], "PixelRepair-Receipt.pdf")
        self.assertTrue(client.media.observed["name"].isascii())
        self.assertEqual(client.media.observed["content"], payload)
        self.assertEqual(client.media.observed["caption"], "متن همراه رسید")
        self.assertTrue(client.media.observed["as_document"])

        first, later, final = client.calls
        self.assertEqual(first["endpoint"], _UPLOAD_ENDPOINT)
        self.assertEqual(first["layer"], 135)
        self.assertEqual(first["flags"], 128)
        self.assertEqual(first["kind"], "upload")
        self.assertIn("peer", first["params"])
        self.assertIn("totalFileSize", first["params"])
        self.assertEqual(later["endpoint"], _UPLOAD_ENDPOINT)
        self.assertNotIn("peer", later["params"])
        self.assertNotIn("totalFileSize", later["params"])
        self.assertEqual(final["endpoint"], _UPLOAD_ENDPOINT)
        self.assertEqual(final["method"], "messages.sendMedia")
        self.assertEqual(
            (client.settings.endpoint, client.settings.layer, client.settings.flags),
            (None, 135, 32),
        )

    def test_photo_mode_uses_photo_media_instead_of_document(self):
        client = FakeClient()
        payload = b"fake png bytes"

        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "sample.png"
            original.write_bytes(payload)

            with (
                patch.object(eitaa_client, "_secret", side_effect=lambda key: {
                    "token": "test-token", "phone": "09123456789", "imei": "test-imei"
                }[key]),
                patch.object(eitaa_client, "_client", return_value=client),
                patch.object(eitaa_client, "_resolve_contact", new=lambda *args: asyncio.sleep(0, result=object())),
            ):
                result = send_document("09111111111", original, "توضیح زیر عکس", "مشتری", as_document=False)

        self.assertTrue(result["accepted"])
        self.assertFalse(client.media.observed["as_document"])
        self.assertEqual(client.media.observed["caption"], "توضیح زیر عکس")

    def test_unacknowledged_upload_part_stops_send(self):
        class RejectingClient(FakeClient):
            async def invoke(self, method, params=None, *, kind="client", token=None):
                if method == "upload.saveFilePart":
                    return False
                return await super().invoke(method, params, kind=kind, token=token)

        client = RejectingClient()
        require_upload_acknowledgements(client)

        async def call():
            with self.assertRaises(eitaa_client.EitaaError):
                await client.invoke("upload.saveFilePart", {"file_part": 0}, kind="upload")

        asyncio.run(call())

    def test_pdf_signature_is_validated_before_upload(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "not-a-pdf.pdf"
            path.write_bytes(b"not a pdf")
            with self.assertRaises(eitaa_client.EitaaError):
                validate_upload_file(path)

    def test_empty_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "empty.bin"
            path.write_bytes(b"")
            with self.assertRaises(eitaa_client.EitaaError):
                validate_upload_file(path)


if __name__ == "__main__":
    unittest.main()
