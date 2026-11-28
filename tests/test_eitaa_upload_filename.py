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




if __name__ == "__main__":
    unittest.main()
