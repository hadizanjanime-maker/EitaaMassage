"""Excel contact import with flexible Persian/English column names."""
from pathlib import Path
from openpyxl import load_workbook
from app.phone_normalizer import normalize_phone

PHONE_HEADERS = {"phone", "mobile", "number", "شماره", "شماره تلفن", "شماره همراه", "موبایل", "تلفن"}
NAME_HEADERS = {"name", "fullname", "full name", "نام", "نام و نام خانوادگی"}
CONSENT_HEADERS = {"consent", "optin", "opt-in", "رضایت", "مجاز", "اجازه ارسال"}

def _key(value):
    return str(value or "").strip().lower().replace("_", " ")

def import_contacts(path: str | Path):
    workbook = load_workbook(Path(path), read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    try:
        headers = [_key(v) for v in next(rows)]
    except StopIteration:
        return []
    phone_i = next((i for i, h in enumerate(headers) if h in PHONE_HEADERS), None)
    name_i = next((i for i, h in enumerate(headers) if h in NAME_HEADERS), None)
    consent_i = next((i for i, h in enumerate(headers) if h in CONSENT_HEADERS), None)
    if phone_i is None:
        raise ValueError("ستون شماره تلفن پیدا نشد. عنوان ستون باید phone یا mobile یا شماره همراه باشد.")
    result, seen = [], set()
    for row in rows:
        raw = row[phone_i] if phone_i < len(row) else ""
        phone = normalize_phone(raw)
        if not phone or phone in seen:
            continue
        seen.add(phone)
        name = str(row[name_i] or "").strip() if name_i is not None and name_i < len(row) else ""
        consent = False
        if consent_i is not None and consent_i < len(row):
            value = str(row[consent_i] or "").strip().lower()
            consent = value in {"1", "true", "yes", "y", "بله", "دارد", "مجاز", "رضایت دارد"}
        result.append({"phone": phone, "name": name, "consent": consent})
    return result
