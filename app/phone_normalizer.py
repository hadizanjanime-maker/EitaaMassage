"""Iranian mobile number normalization helpers."""
import re

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

def normalize_phone(value: object) -> str:
    """Return canonical E.164 digits (989xxxxxxxxx), or an empty string."""
    raw = str(value or "").translate(_DIGITS).strip()
    digits = re.sub(r"\\D", "", raw)
    if digits.startswith("0098"):
        digits = digits[2:]
    elif digits.startswith("098"):
        digits = digits[1:]
    elif digits.startswith("98"):
        pass
    elif digits.startswith("0"):
        digits = "98" + digits[1:]
    elif len(digits) == 10 and digits.startswith("9"):
        digits = "98" + digits
    if len(digits) == 12 and digits.startswith("989") and digits[3].isdigit():
        return digits
    return ""

def display_phone(value: str) -> str:
    digits = normalize_phone(value)
    return "0" + digits[2:] if digits else str(value or "")
