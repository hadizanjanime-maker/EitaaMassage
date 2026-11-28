"""Personal Eitaa account client, following PixelRepair's pinned eitaa-cli flow."""
from __future__ import annotations
import asyncio
import re
import shutil
import sys
import uuid
import tempfile
from pathlib import Path
from app.storage import data_dir
from app.phone_normalizer import normalize_phone

SERVICE = "EitaaMassage.PersonalAccount"

class EitaaError(RuntimeError): pass
class RecipientNotFound(EitaaError): pass

def _keyring():
    if sys.platform != "win32":
        raise EitaaError("ذخیره امن نشست در این نسخه فقط روی Windows Credential Manager فعال است.")
    try:
        import keyring
        from keyring.backends.Windows import WinVaultKeyring
    except ImportError as exc:
        raise EitaaError("بسته keyring نصب نیست؛ run.bat را دوباره اجرا کنید.") from exc
    keyring.set_keyring(WinVaultKeyring())
    return keyring

def _secret(name):
    return _keyring().get_password(SERVICE, name) or ""

def _save(name, value):
    _keyring().set_password(SERVICE, name, value)

def _delete(name):
    kr = _keyring()
    try: kr.delete_password(SERVICE, name)
    except kr.errors.PasswordDeleteError: pass

def _library():
    try:
        from eitaa_cli import EitaaClient
        from eitaa_cli.config import EitaaSettings
        from eitaa_cli.session import SessionProfile, generate_imei
    except ImportError as exc:
        raise EitaaError(f"کتابخانه eitaa-cli در محیط برنامه نصب نیست: {exc}") from exc
    return EitaaClient, EitaaSettings, SessionProfile, generate_imei

def _client(token="", phone="", imei=""):
    EitaaClient, EitaaSettings, SessionProfile, generate_imei = _library()
    # The library's default JSON session store is deliberately not used.
    client = EitaaClient(EitaaSettings(session_file=Path(tempfile.gettempdir()) / f"eitaamassage-unused-{uuid.uuid4().hex}.json"))
    client.profile = SessionProfile(name="eitaamassage", phone_number=phone,
                                    token=token, imei=imei or generate_imei())
    return client

def _run(coro):
    try: asyncio.get_running_loop()
    except RuntimeError: return asyncio.run(coro)
    coro.close()
    raise EitaaError("عملیات ایتا از داخل حلقه ناهمگام دیگری قابل اجرا نیست.")

def request_login_code(phone_number):
    canonical = normalize_phone(phone_number)
    if not canonical: raise EitaaError("شماره همراه حساب ایتا معتبر نیست.")
    # PixelRepair requests the login challenge using the local 09… format.
    phone = "0" + canonical[2:]
    async def op():
        client = _client(phone=phone)
        try:
            challenge = await client.auth.request_code(phone)
            return {"phone_number": challenge.phone_number,
                    "phone_code_hash": challenge.phone_code_hash,
                    "delivery": challenge.delivery.value,
                    "timeout_seconds": challenge.timeout_seconds,
                    "imei": client.profile.imei}
        finally: await client.close()
    try: return _run(op())
    except EitaaError: raise
    except Exception as exc: raise EitaaError(f"دریافت کد ورود ناموفق بود: {exc}") from exc

def complete_login(challenge, code):
    if not isinstance(challenge, dict): raise EitaaError("درخواست ورود منقضی شده است.")
    phone = str(challenge.get("phone_number", ""))
    code = str(code).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip()
    code_hash, imei = str(challenge.get("phone_code_hash", "")), str(challenge.get("imei", ""))
    if not all((phone, code, code_hash, imei)): raise EitaaError("اطلاعات ورود ناقص است.")
    async def op():
        client = _client(phone=phone, imei=imei)
        try:
            auth = await client.auth.sign_in(phone, code_hash, code, save=False)
            if auth.get("_") != "auth.authorization":
                raise EitaaError("ورود عادی پذیرفته نشد؛ ممکن است رمز دومرحله‌ای یا تأیید تکمیلی لازم باشد. این نسخه هنوز ورود با رمز دومرحله‌ای را پیاده‌سازی نکرده است.")
            token = str(client.profile.token or auth.get("token", "")).strip()
            if not token: raise EitaaError("نشست معتبر از ایتا دریافت نشد.")
            saved = []
            try:
                for key, value in (("token", token), ("phone", phone), ("imei", client.profile.imei or imei)):
                    _save(key, value); saved.append(key)
            except Exception:
                for key in saved: _delete(key)
                raise
            return {"phone_number": phone}
        finally: await client.close()
    try: return _run(op())
    except EitaaError: raise
    except Exception as exc: raise EitaaError(f"ورود به ایتا انجام نشد: {exc}") from exc

def account_status():
    return {"connected": bool(_secret("token")), "phone_number": _secret("phone")}

def disconnect():
    token, phone, imei = _secret("token"), _secret("phone"), _secret("imei")
    if token:
        async def op():
            client = _client(token=token, phone=phone, imei=imei)
            try: await client.auth.logout(clear_local=False)
            finally: await client.close()
        try: _run(op())
        except Exception: pass
    for key in ("token", "phone", "imei"): _delete(key)

async def _resolve_contact(client, mobile, name=""):
    def find(users, allowed=None):
        allowed = {str(x) for x in (allowed or set())}
        for user in users or []:
            if not isinstance(user, dict): continue
            match = normalize_phone(user.get("phone", "")) == mobile
            imported = str(user.get("id", "")) in allowed
            if (match or imported) and user.get("access_hash") is not None: return user
        return None
    response = await client.invoke_object("contacts.getContacts", {"hash": 0})
    user = find(response.get("users", []) if isinstance(response, dict) else [])
    if user is None:
        parts = str(name or "").strip().split(maxsplit=1)
        first, last = (parts[0], parts[1] if len(parts)>1 else "") if parts else ("مخاطب", "")
        client_id = uuid.uuid4().int & ((1 << 63)-1) or 1
        imported = await client.invoke_object("contacts.importContacts", {"contacts":[{
            "_":"inputPhoneContact", "client_id":client_id, "phone":mobile,
            "first_name":first, "last_name":last}]})
        users = imported.get("users", []) if isinstance(imported, dict) else []
        rows = imported.get("imported", []) if isinstance(imported, dict) else []
        ids = {str(row.get("user_id")) for row in rows if isinstance(row, dict) and row.get("user_id") is not None}
        user = find(users, ids)
        if user is None:
            refreshed = await client.invoke_object("contacts.getContacts", {"hash":0})
            user = find(refreshed.get("users", []) if isinstance(refreshed, dict) else [], ids)
    if user is None:
        raise RecipientNotFound("این شماره به حساب ایتا متصل نیست یا ایتا اجازه افزودن آن را نداد؛ پیام ارسال نشد.")
    return await client.peers.resolve(user)

def _send(phone, name, action):
    mobile = normalize_phone(phone)
    if not mobile: raise RecipientNotFound("شماره مخاطب معتبر نیست.")
    token, account_phone, imei = _secret("token"), _secret("phone"), _secret("imei")
    if not token: raise EitaaError("ابتدا حساب شخصی ایتا را متصل کنید.")
    async def op():
        client = _client(token=token, phone=account_phone, imei=imei)
        try:
            peer = await _resolve_contact(client, mobile, name)
            return await action(client, peer)
        finally: await client.close()
    try: return _run(op())
    except (EitaaError, RecipientNotFound): raise
    except Exception as exc: raise EitaaError(f"ارسال از حساب شخصی ایتا ناموفق بود: {exc}") from exc

def send_text(phone, text, name=""):
    body = str(text or "").strip()
    if not body: raise EitaaError("متن پیام خالی است.")
    def action(client, peer):
        return client.messages.send_text(peer, body)
    _send(phone, name, action)
    return {"accepted": True}

def _safe_upload_suffix(path: Path) -> str:
    """Keep a valid ASCII extension while removing risky original filename data."""
    suffix = path.suffix.lower()
    return suffix if re.fullmatch(r"\.[a-z0-9]{1,10}", suffix) else ".bin"


# Eitaa's media gateway requires a dedicated upload envelope profile.
# This is the same protocol correction used by PixelRepair's proven document path.
_UPLOAD_METHODS = {"upload.saveFilePart", "upload.saveBigFilePart"}
_UPLOAD_SEND_METHODS = _UPLOAD_METHODS | {"messages.sendMedia"}
_UPLOAD_ENDPOINT = "https://alzheimer.eitaa.com/eitaa/"
_UPLOAD_LAYER = 135
_UPLOAD_ENVELOPE_FLAGS = 128

def _require_upload_acknowledgements(client):
    """Apply Eitaa's media upload profile and validate every part acknowledgement."""
    original_invoke = client.invoke
    settings = client.settings

    async def checked_invoke(method, params=None, *, kind="client", token=None):
        upload_call = method in _UPLOAD_SEND_METHODS
        call_params = params

        # Eitaa accepts peer/totalFileSize flags only on the first chunk.
        # The pinned eitaa-cli currently repeats them on every chunk.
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
            raise EitaaError(
                "سرور ایتا یکی از بخش‌های فایل را تأیید نکرد؛ ارسال نهایی متوقف شد."
            )
        return result

    client.invoke = checked_invoke

def send_file(phone, file_path, caption="", name=""):
    path = Path(file_path).expanduser().resolve()
    if not path.is_file() or path.stat().st_size <= 0: raise EitaaError("فایل انتخاب‌شده وجود ندارد یا خالی است.")
    # Match PixelRepair's proven workaround: the Eitaa media gateway receives
    # a short ASCII basename, never a Persian/long/user-controlled filename.
    # Keep the original extension so eitaa-cli detects the correct MIME type.
    async def action(client, peer):
        # Install Eitaa's required upload endpoint/envelope and per-part flags
        # before MediaService invokes upload.saveFilePart / messages.sendMedia.
        _require_upload_acknowledgements(client)
        # Keep the temporary file alive until the upload coroutine has finished.
        with tempfile.TemporaryDirectory(prefix="eitaamassage-upload-") as temp_dir:
            # Mirror PixelRepair's verified media workaround exactly:
            # stable short ASCII filename and document upload (not photo mode).
            # Keep a matching extension for non-PDF attachments so MIME detection
            # still reflects the actual file type.
            suffix = _safe_upload_suffix(path)
            if suffix == ".pdf":
                upload_name = "PixelRepair-Receipt.pdf"
            else:
                upload_name = f"PixelRepair-File{suffix}"
            upload_path = Path(temp_dir) / upload_name
            shutil.copyfile(path, upload_path)
            return await client.media.send_file(
                peer, upload_path, caption=str(caption or ""), as_document=True
            )
    result = _send(phone, name, action)
    message_id = result.get("id", "") if isinstance(result, dict) else ""
    return {"accepted": True, "message_id": str(message_id or "")}

