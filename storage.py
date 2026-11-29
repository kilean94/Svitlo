"""Пути, настройки, кэш графика и автозапуск. Всё лежит в папке data/."""
import json
import os
import sys
import time
from pathlib import Path

if getattr(sys, "frozen", False):          # запущено как Svitlo.exe
    BASE = Path(sys.executable).resolve().parent
else:                                      # запущено как Svitlo.pyw
    BASE = Path(__file__).resolve().parent.parent
DATA_DIR = BASE / "data"
SETTINGS_FILE = DATA_DIR / "settings.json"
CACHE_FILE = DATA_DIR / "cache.json"
ERROR_LOG = DATA_DIR / "error.log"

DEFAULTS = {
    "country": "UA",
    "region_id": "",
    "group": "",
    "place": "",          # необязательная подпись: свой город / посёлок
    "x": None,
    "y": None,
    "compact": False,
    "topmost": True,
}


def _ensure_dir():
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


def load_settings():
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return s


def save_settings(s):
    _ensure_dir()
    try:
        SETTINGS_FILE.write_text(
            json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def is_configured(s):
    return bool(s.get("country") and s.get("region_id") and s.get("group"))


def save_cache(url, payload):
    _ensure_dir()
    try:
        CACHE_FILE.write_text(
            json.dumps({"url": url, "saved_at": time.time(), "payload": payload},
                       ensure_ascii=False),
            encoding="utf-8")
    except OSError:
        pass


def load_cache(url):
    """(payload, saved_at) для этого адреса или (None, None)."""
    try:
        obj = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        if obj.get("url") == url:
            return obj["payload"], obj["saved_at"]
    except (OSError, ValueError, KeyError):
        pass
    return None, None


def log_error(text):
    _ensure_dir()
    try:
        with ERROR_LOG.open("a", encoding="utf-8") as f:
            f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')}\n{text}\n")
    except OSError:
        pass


# ----------------------------------------------------------- автозапуск ---

def startup_file():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return (Path(appdata) / "Microsoft" / "Windows" / "Start Menu"
            / "Programs" / "Startup" / "Svitlo_autostart.vbs")


def autostart_enabled():
    p = startup_file()
    return bool(p and p.exists())


def set_autostart(on):
    """Автозапуск через .vbs — без окна консоли. True, если получилось."""
    p = startup_file()
    if not p:
        return False
    try:
        if on:
            p.parent.mkdir(parents=True, exist_ok=True)
            if getattr(sys, "frozen", False):
                cmd = f'""{sys.executable}""'
            else:
                pyw = Path(sys.executable).with_name("pythonw.exe")
                exe = pyw if pyw.exists() else Path(sys.executable)
                launcher = BASE / "Svitlo.pyw"
                cmd = f'""{exe}"" ""{launcher}""'
            p.write_text(
                'CreateObject("WScript.Shell").Run "' + cmd + '", 0, False\r\n',
                encoding="utf-8")
        elif p.exists():
            p.unlink()
        return True
    except OSError:
        return False
