"""PDF/document delivery using the same dedicated upload workflow as PixelRepair."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from app import eitaa_client


_UPLOAD_METHODS = {"upload.saveFilePart", "upload.saveBigFilePart"}
_UPLOAD_SEND_METHODS = _UPLOAD_METHODS | {"messages.sendMedia"}
_UPLOAD_ENDPOINT = "https://alzheimer.eitaa.com/eitaa/"
_UPLOAD_LAYER = 135
_UPLOAD_ENVELOPE_FLAGS = 128


def validate_upload_file(path: Path) -> int:
    if not path.is_file():
        raise eitaa_client.EitaaError("فایل ارسالی پیدا نشد.")
    size = path.stat().st_size
    if size <= 0:
        raise eitaa_client.EitaaError("فایل ارسالی خالی است.")
    if path.suffix.lower() == ".pdf":
        try:
            with path.open("rb") as handle:
                signature = handle.read(5)
        except OSError as error:
            raise eitaa_client.EitaaError(f"فایل PDF قابل خواندن نیست: {error}") from error
        if signature != b"%PDF-":
            raise eitaa_client.EitaaError("فایل انتخاب‌شده PDF معتبر نیست؛ ارسال متوقف شد.")
    return size


def require_upload_acknowledgements(client: Any) -> None:
    """Mirror PixelRepair's dedicated endpoint, envelope and part-ack workflow."""
    original_invoke = client.invoke
    settings = client.settings

    async def checked_invoke(method, params=None, *, kind="client", token=None):
        upload_call = method in _UPLOAD_SEND_METHODS
        call_params = params

        # The web API accepts peer and totalFileSize on the first part only.
        if method in _UPLOAD_METHODS and params is not None:
            try:
                part_number = int(params.get("file_part", 0))
            except (TypeError, ValueError):
                part_number = 0
            if part_number > 0:
                call_params = dict(params)
                call_params.pop("peer", None)
                call_params.pop("totalFileSize", None)

        if upload_call:
            previous_profile = (settings.endpoint, settings.layer, settings.flags)
            settings.endpoint = _UPLOAD_ENDPOINT
            settings.layer = _UPLOAD_LAYER
            settings.flags = _UPLOAD_ENVELOPE_FLAGS
            effective_kind = "upload"
        else:
            previous_profile = None
            effective_kind = kind

        try:
            if token is None:
                result = await original_invoke(method, call_params, kind=effective_kind)
            else:
                result = await original_invoke(
                    method, call_params, kind=effective_kind, token=token
                )
        finally:
            if previous_profile is not None:
                settings.endpoint, settings.layer, settings.flags = previous_profile

        if method in _UPLOAD_METHODS and result is not True:
            raise eitaa_client.EitaaError(
                "سرور ایتا یکی از بخش‌های فایل را تأیید نکرد؛ ارسال نهایی متوقف شد."
            )
        return result

    client.invoke = checked_invoke


def send_document(phone: str, file_path: str | Path, caption: str = "", name: str = "", *, as_document: bool = True) -> dict:
    mobile = eitaa_client.normalize_phone(phone)
    path = Path(file_path).expanduser().resolve()
    if not mobile:
        raise eitaa_client.RecipientNotFound("شماره همراه معتبر نیست.")
    source_size = validate_upload_file(path)

    token = eitaa_client._secret("token")
    account_phone = eitaa_client._secret("phone")
    imei = eitaa_client._secret("imei")
    if not token:
        raise eitaa_client.EitaaError("ابتدا حساب شخصی ایتا را متصل کنید.")

    async def operation():
        client = eitaa_client._client(token=token, phone=account_phone, imei=imei)
        try:
            # Same order as PixelRepair: configure the media transport before
            # resolving the recipient, then upload through the pinned workflow.
            require_upload_acknowledgements(client)
            peer = await eitaa_client._resolve_contact(client, mobile, name)
            with tempfile.TemporaryDirectory(prefix="eitaamassage-upload-") as temp_dir:
                suffix = path.suffix.lower()
                if not suffix or len(suffix) > 10 or not suffix[1:].isalnum():
                    suffix = ".bin"
                upload_name = "PixelRepair-Receipt.pdf" if suffix == ".pdf" else f"PixelRepair-File{suffix}"
                upload_path = Path(temp_dir) / upload_name
                shutil.copyfile(path, upload_path)
                copied_size = validate_upload_file(upload_path)
                if copied_size != source_size:
                    raise eitaa_client.EitaaError(
                        "اندازه فایل موقت با فایل اصلی یکسان نیست؛ ارسال متوقف شد."
                    )
                sent = await client.media.send_file(
                    peer, upload_path, caption=str(caption or ""), as_document=as_document
                )
            message_id = sent.get("id", "") if isinstance(sent, dict) else ""
            return {"accepted": True, "message_id": str(message_id or "")}
        finally:
            await client.close()

    try:
        return eitaa_client._run(operation())
    except (eitaa_client.EitaaError, eitaa_client.RecipientNotFound):
        raise
    except Exception as error:
        raise eitaa_client.EitaaError(
            f"ارسال فایل با حساب شخصی ایتا انجام نشد: {type(error).__name__}: {error}"
        ) from error
