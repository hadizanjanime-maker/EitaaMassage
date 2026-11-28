import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import eitaa_client


class FakeMedia:
    def __init__(self):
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
        return {"id": 123}


class FakeClient:
    def __init__(self):
        self.media = FakeMedia()
        self.settings = SimpleNamespace(endpoint=None, layer=135, flags=32)

    async def invoke(self, method, params=None, *, kind="client", token=None):
        return True


class EitaaUploadFilenameTests(unittest.TestCase):
    def test_send_file_uses_short_ascii_filename_and_preserves_content(self):
        client = FakeClient()
        peer = object()
        payload = b"%PDF-1.7 test receipt"

        with tempfile.TemporaryDirectory() as folder:
            original = Path(folder) / "رسید تعمیرگاه با نام بسیار طولانی.pdf"
            original.write_bytes(payload)

            def run_action(phone, name, action):
                return asyncio.run(action(client, peer))

            with patch.object(eitaa_client, "_send", side_effect=run_action):
                result = eitaa_client.send_file(
                    "09123456789", original, "متن همراه رسید", "مشتری"
                )

        self.assertEqual(result["message_id"], "123")
        self.assertTrue(client.media.observed["exists_during_upload"])
        self.assertEqual(client.media.observed["name"], "PixelRepair-Receipt.pdf")
        self.assertTrue(client.media.observed["name"].isascii())
        self.assertEqual(client.media.observed["content"], payload)
        self.assertEqual(client.media.observed["caption"], "متن همراه رسید")
        self.assertTrue(client.media.observed["as_document"])

    def test_safe_suffix_rejects_non_ascii_or_unusual_extension(self):
        self.assertEqual(
            eitaa_client._safe_upload_suffix(Path("تصویر.PnG")), ".png"
        )
        self.assertEqual(
            eitaa_client._safe_upload_suffix(Path("archive.پی‌دی‌اف")), ".bin"
        )


    def test_upload_protocol_matches_pixelrepair_profile_and_chunk_flags(self):
        calls = []
        settings = SimpleNamespace(endpoint=None, layer=135, flags=32)

        class FakeClient:
            def __init__(self):
                self.settings = settings

            async def invoke(self, method, params=None, *, kind="client", token=None):
                calls.append((
                    method, dict(params or {}), kind,
                    settings.endpoint, settings.layer, settings.flags,
                ))
                return True if method in eitaa_client._UPLOAD_METHODS else {"_": "updates"}

        client = FakeClient()
        eitaa_client._require_upload_acknowledgements(client)

        async def invoke_sequence():
            await client.invoke("upload.saveFilePart", {
                "file_id": 7, "file_part": 0, "bytes": b"a",
                "totalFileSize": 2, "peer": {"_": "inputPeerUser"},
            }, kind="upload")
            await client.invoke("upload.saveFilePart", {
                "file_id": 7, "file_part": 1, "bytes": b"b",
                "totalFileSize": 2, "peer": {"_": "inputPeerUser"},
            }, kind="upload")
            await client.invoke("messages.sendMedia", {"media": {}}, kind="client")
            await client.invoke("messages.sendMessage", {"message": "test"}, kind="client")

        asyncio.run(invoke_sequence())
        self.assertEqual([row[0] for row in calls], [
            "upload.saveFilePart", "upload.saveFilePart",
            "messages.sendMedia", "messages.sendMessage",
        ])
        first, second, final_send, text_send = calls
        for row in (first, second, final_send):
            self.assertEqual(row[2:], (
                "upload", eitaa_client._UPLOAD_ENDPOINT, 135, 128
            ))
        self.assertIn("peer", first[1])
        self.assertIn("totalFileSize", first[1])
        self.assertNotIn("peer", second[1])
        self.assertNotIn("totalFileSize", second[1])
        self.assertEqual(text_send[2], "client")
        self.assertIsNone(text_send[3])
        self.assertEqual(text_send[4:], (135, 32))
        self.assertEqual((settings.endpoint, settings.layer, settings.flags), (None, 135, 32))

    def test_unacknowledged_upload_part_aborts(self):
        settings = SimpleNamespace(endpoint=None, layer=135, flags=32)

        class FakeClient:
            def __init__(self):
                self.settings = settings
                self.calls = []

            async def invoke(self, method, params=None, *, kind="client", token=None):
                self.calls.append(method)
                return False

        client = FakeClient()
        eitaa_client._require_upload_acknowledgements(client)
        with self.assertRaisesRegex(eitaa_client.EitaaError, "تأیید نکرد"):
            asyncio.run(client.invoke("upload.saveFilePart", {
                "file_id": 1, "file_part": 0, "bytes": b"x",
                "totalFileSize": 1,
            }, kind="upload"))
        self.assertEqual(client.calls, ["upload.saveFilePart"])
        self.assertEqual((settings.endpoint, settings.layer, settings.flags), (None, 135, 32))


if __name__ == "__main__":
    unittest.main()
