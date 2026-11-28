"""Non-secret user preferences."""
import json
from pathlib import Path
from app.storage import data_dir

def load_settings():
    path = data_dir() / "settings.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"signature": "", "delay_seconds": 15}

def save_settings(settings):
    safe = {
        "signature": str(settings.get("signature", ""))[:1000],
        "delay_seconds": max(10, min(120, int(settings.get("delay_seconds", 15)))),
    }
    path = data_dir() / "settings.json"
    path.write_text(json.dumps(safe, ensure_ascii=False, indent=2), encoding="utf-8")
    return safe
