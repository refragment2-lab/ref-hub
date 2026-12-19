"""RE:F Hub – Basis: Version, Pfade, Einstellungen, Log, Assets, Patches."""
import os, sys, json, logging, importlib.util, traceback, datetime

VERSION = "1.0.1"
APP_NAME = "RE:F Hub"
APP_ID = "RE-F Hub"                       # für Ordnernamen (kein Doppelpunkt unter Windows)
DEFAULT_CATALOG = "https://raw.githubusercontent.com/refragment2-lab/ref-hub/main/catalog/catalog.json"

FROZEN = getattr(sys, "frozen", False)
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.environ
DATA_DIR = os.path.join(ENV.get("APPDATA", os.path.expanduser("~")), APP_ID)
LOCAL = ENV.get("LOCALAPPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Local"))
DOCS = os.path.join(os.path.expanduser("~"), "Documents")

SETTINGS_FILE = os.path.join(DATA_DIR, "einstellungen.json")
INSTALLED_FILE = os.path.join(DATA_DIR, "installiert.json")
CATALOG_CACHE = os.path.join(DATA_DIR, "katalog_cache.json")
LOG_DIR = os.path.join(DATA_DIR, "logs")

# Pfade, die jeder selbst einstellen kann (Bezeichnung, Standard, Pflicht?)
PATH_KEYS = {
    "tools_dir":   ("Installationsordner für Tools", os.path.join(LOCAL, "RE-F", "Tools"), True),
    "vst3_dir":    ("VST3-Ordner", r"C:\Program Files\Common Files\VST3", True),
    "cache_dir":   ("Download-Zwischenspeicher", os.path.join(LOCAL, "RE-F", "Downloads"), True),
    "fl_exe":      ("FL Studio (FL64.exe)", "", False),
    "fl_user_dir": ("FL Studio Benutzerdaten", os.path.join(DOCS, "Image-Line", "FL Studio"), False),
    "ableton_exe": ("Ableton Live (.exe)", "", False),
    "ableton_lib": ("Ableton User Library", os.path.join(DOCS, "Ableton", "User Library"), False),
    "python310":   ("Python 3.10 (python.exe)", "", False),
}

DEFAULTS = {
    "catalog_url": DEFAULT_CATALOG,
    "paths": {k: v[1] for k, v in PATH_KEYS.items()},
    "startsound": True,
    "spende_gefragt": False,
    "filter": "alle",
}

LOADED_PATCHES = []
log = logging.getLogger("refhub")


def setup_logging():
    os.makedirs(LOG_DIR, exist_ok=True)
    fn = os.path.join(LOG_DIR, "hub_" + datetime.date.today().isoformat() + ".txt")
    log.setLevel(logging.INFO)
    if not log.handlers:
        h = logging.FileHandler(fn, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
    log.info("==== %s v%s | Python %s | exe=%s ====", APP_NAME, VERSION, sys.version.split()[0], FROZEN)
    return fn


def _read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:
        log.warning("Datei nicht lesbar %s: %s", path, e)
        return default


def write_json(path, data):
    """Atomar schreiben: erst .tmp, dann ersetzen -> nie halbe Datei."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


class Settings:
    def __init__(self):
        d = _read_json(SETTINGS_FILE, {})
        self.data = json.loads(json.dumps(DEFAULTS))
        for k, v in d.items():
            if k == "paths" and isinstance(v, dict):
                self.data["paths"].update({pk: pv for pk, pv in v.items() if isinstance(pv, str)})
            else:
                self.data[k] = v

    def path(self, key):
        return os.path.expandvars(self.data["paths"].get(key) or "")

    def set_path(self, key, value):
        self.data["paths"][key] = value
        self.save()

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v
        self.save()

    def save(self):
        try:
            write_json(SETTINGS_FILE, self.data)
        except Exception as e:
            log.error("Einstellungen nicht gespeichert: %s", e)

    def export(self, path):
        write_json(path, self.data)

    def import_(self, path):
        d = _read_json(path, None)
        if not isinstance(d, dict):
            raise ValueError("Keine gültige Einstellungsdatei")
        self.data["paths"].update(d.get("paths", {}))
        if "catalog_url" in d:
            self.data["catalog_url"] = d["catalog_url"]
        self.save()


def load_installed():
    return _read_json(INSTALLED_FILE, {})


def save_installed(d):
    write_json(INSTALLED_FILE, d)


# ---------- Assets (austauschbar) ----------
def asset(name):
    """Sucht zuerst in %APPDATA%\\RE-F Hub\\assets, dann neben der EXE."""
    for d in (os.path.join(DATA_DIR, "assets"), os.path.join(APP_DIR, "assets")):
        p = os.path.join(d, name)
        if os.path.isfile(p):
            return p
    return None


USER_ASSETS = os.path.join(DATA_DIR, "assets")
SOUND_EXTS = (".wav", ".flac", ".mp3", ".ogg")
IMAGE_EXTS = (".png",)


def asset_any(base, exts):
    """Eigene Datei (APPDATA) hat immer Vorrang – egal welche Endung."""
    for d in (USER_ASSETS, os.path.join(APP_DIR, "assets")):
        for e in exts:
            p = os.path.join(d, base + e)
            if os.path.isfile(p):
                return p
    return None


def user_asset(base, exts):
    """Eigene (vom Nutzer gewählte) Datei, falls vorhanden."""
    for e in exts:
        p = os.path.join(USER_ASSETS, base + e)
        if os.path.isfile(p):
            return p
    return None


def set_user_asset(base, src, exts):
    """Kopiert src als eigene Datei <base><endung> in den Benutzer-Assets-Ordner. Das Original bleibt unangetastet.
    Eine vorherige eigene Datei wird zu <base>_vorher<endung> umbenannt (nicht gelöscht)."""
    import shutil
    ext = os.path.splitext(src)[1].lower()
    if ext not in exts:
        raise ValueError(f"Dateityp {ext} nicht unterstützt ({', '.join(exts)})")
    os.makedirs(USER_ASSETS, exist_ok=True)
    old = user_asset(base, exts)
    if old:
        bak = os.path.join(USER_ASSETS, base + "_vorher" + os.path.splitext(old)[1])
        if os.path.exists(bak):
            os.remove(bak)                 # nur unsere eigene Sicherungskopie
        os.replace(old, bak)
    dst = os.path.join(USER_ASSETS, base + ext)
    shutil.copyfile(src, dst)
    return dst


def reset_user_asset(base, exts):
    """Eigene Datei beiseitelegen (umbenennen) -> mitgelieferte Datei gilt wieder."""
    old = user_asset(base, exts)
    if old:
        bak = os.path.join(USER_ASSETS, base + "_vorher" + os.path.splitext(old)[1])
        if os.path.exists(bak):
            os.remove(bak)
        os.replace(old, bak)
    return old


def find_local_catalog():
    """Für den Testmodus: catalog.json im Projektordner neben/über der EXE suchen."""
    d = APP_DIR
    for _ in range(4):
        p = os.path.join(d, "catalog", "catalog.json")
        if os.path.isfile(p):
            return p
        d = os.path.dirname(d)
    return None


def theme():
    t = {"hintergrund": "#1b1528", "flaeche": "#2a2140", "karte": "#3a2e55", "rahmen": "#6a588f",
         "text": "#f3ecff", "text_schwach": "#a99bc4", "akzent": "#fd9e4c", "akzent_hell": "#ffb877",
         "ok": "#5fd38d", "warnung": "#ffc34d", "fehler": "#ff5c6c", "logo_tint": "#fd9e4c",
         "startlogo_tint": "#fd9e4c", "startsound": True}
    p = asset("theme.json")
    if p:
        t.update({k: v for k, v in _read_json(p, {}).items() if not k.startswith("_")})
    return t


def load_patches(ctx):
    pdir = os.path.join(APP_DIR, "patches")
    if not os.path.isdir(pdir):
        return
    for fn in sorted(os.listdir(pdir)):
        if fn.endswith(".py") and not fn.startswith("_"):
            try:
                spec = importlib.util.spec_from_file_location("hubpatch_" + fn[:-3], os.path.join(pdir, fn))
                m = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(m)
                if hasattr(m, "apply"):
                    m.apply(ctx)
                LOADED_PATCHES.append(fn)
            except Exception:
                log.error("Patch %s fehlgeschlagen:\n%s", fn, traceback.format_exc())
    log.info("Patches: %s", LOADED_PATCHES or "keine")


def vtuple(v):
    out = []
    for p in str(v).replace("-", ".").split("."):
        n = "".join(c for c in p if c.isdigit())
        out.append(int(n) if n else 0)
    return tuple(out + [0] * (4 - len(out)))


def newer(a, b):
    """True wenn Version a neuer als b."""
    return vtuple(a) > vtuple(b)
