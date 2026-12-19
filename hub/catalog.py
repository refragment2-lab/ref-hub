"""Katalog laden (online, sonst Zwischenspeicher) und Einträge prüfen."""
import os, json, urllib.request, urllib.parse, time
import core
from core import log

UA = {"User-Agent": f"RE-F-Hub/{core.VERSION}"}
TYPES = ("portable", "vst3", "html")


def _is_url(s):
    return s.startswith(("http://", "https://"))


def resolve(base, ref):
    """Relativen Pfad im Katalog gegen den Katalog-Ort auflösen."""
    if not ref or _is_url(ref) or os.path.isabs(ref):
        return ref
    if _is_url(base):
        return urllib.parse.urljoin(base, ref)
    return os.path.normpath(os.path.join(os.path.dirname(base), ref))


def fetch_bytes(src, timeout=15):
    if _is_url(src):
        req = urllib.request.Request(src, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    with open(src, "rb") as f:
        return f.read()


def load(url):
    """-> (katalog, quelle) quelle = 'online' | 'zwischenspeicher'. Wirft nur, wenn beides fehlt."""
    try:
        data = json.loads(fetch_bytes(url).decode("utf-8"))
        validate(data)
        data["_base"] = url
        for t in data["tools"]:
            t["_base"] = url
        data["_geladen"] = time.strftime("%Y-%m-%d %H:%M")
        core.write_json(core.CATALOG_CACHE, data)
        log.info("Katalog online geladen: %d Tools", len(data["tools"]))
        return data, "online"
    except Exception as e:
        log.warning("Katalog online nicht erreichbar (%s) -> Zwischenspeicher", e)
        try:
            with open(core.CATALOG_CACHE, encoding="utf-8") as f:
                data = json.load(f)
            validate(data)
            return data, "zwischenspeicher"
        except Exception as e2:
            raise RuntimeError(f"Kein Katalog verfügbar (online: {e}; offline: {e2})")


def validate(d):
    if not isinstance(d, dict) or not isinstance(d.get("tools"), list):
        raise ValueError("Katalog ohne 'tools'-Liste")
    seen = set()
    for t in d["tools"]:
        for k in ("id", "name", "version", "type"):
            if k not in t:
                raise ValueError(f"Tool-Eintrag ohne '{k}': {t.get('id', '?')}")
        if t["type"] not in TYPES:
            raise ValueError(f"{t['id']}: unbekannter Typ {t['type']}")
        if t["id"] in seen:
            raise ValueError(f"doppelte id {t['id']}")
        seen.add(t["id"])
    return True


def tool_status(tool, installed):
    """-> 'bald' | 'neu' | 'installiert' | 'update'"""
    if not (tool.get("package") or {}).get("url"):
        return "bald"
    inst = installed.get(tool["id"])
    if not inst:
        return "neu"
    if not core.newer(tool["version"], inst["version"]):
        return "installiert"
    if inst.get("update_uebersprungen") == tool["version"]:
        return "installiert"           # Nutzer hat genau diese Version übersprungen
    return "update"


def matches(tool, flt, text):
    if flt and flt != "alle":
        tags = set(tool.get("daw", [])) | {tool.get("category", "").lower()}
        if flt not in tags:
            return False
    if text:
        hay = " ".join([tool["name"], tool.get("summary", ""), " ".join(tool.get("tags", []))]).lower()
        return all(w in hay for w in text.lower().split())
    return True
