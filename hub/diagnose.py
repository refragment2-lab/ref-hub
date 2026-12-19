"""Fehlersuche: System, Pfade, Programme, installierte Tools. Plus automatisches Finden von Programmen."""
import os, glob, platform, subprocess, tempfile, urllib.request
import core, catalog, installer
from core import log

PF = [os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")]


def _first(patterns):
    hits = []
    for pat in patterns:
        hits += glob.glob(pat)
    hits = [h for h in hits if os.path.isfile(h)]
    return sorted(hits, reverse=True)[0] if hits else ""


def find_fl():
    return _first([os.path.join(p, "Image-Line", "FL Studio*", "FL64.exe") for p in PF] +
                  [os.path.join(p, "Image-Line", "FL Studio*", "FL.exe") for p in PF])


def find_ableton():
    pd = os.environ.get("ProgramData", r"C:\ProgramData")
    return _first([os.path.join(pd, "Ableton", "Live*", "Program", "Ableton Live*.exe")] +
                  [os.path.join(p, "Ableton", "Live*", "Program", "Ableton Live*.exe") for p in PF])


def find_python310():
    cands = [os.path.join(core.LOCAL, "Programs", "Python", "Python310", "python.exe"),
             os.path.join(PF[0], "Python310", "python.exe"), r"C:\Python310\python.exe"]
    for c in cands:
        if os.path.isfile(c):
            return c
    try:
        r = subprocess.run(["py", "-3.10", "-c", "import sys;print(sys.executable)"], capture_output=True, text=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    except Exception:
        pass
    return ""


FINDERS = {"fl_exe": find_fl, "ableton_exe": find_ableton, "python310": find_python310}


def _writable(d):
    try:
        os.makedirs(d, exist_ok=True)
        fd, p = tempfile.mkstemp(dir=d, prefix="schreibtest_")
        os.close(fd); os.remove(p)
        return True
    except Exception:
        return False


def run(settings, catalog_data=None):
    """-> Liste von Befunden {bereich, name, status: ok|warnung|fehler, text, aktion}"""
    out = []
    add = lambda b, n, s, t, a=None: out.append({"bereich": b, "name": n, "status": s, "text": t, "aktion": a})

    # System
    add("System", "Windows", "ok" if platform.system() == "Windows" else "warnung",
        f"{platform.system()} {platform.release()} ({platform.machine()})")
    try:
        catalog.fetch_bytes(settings["catalog_url"], timeout=8)
        add("System", "Katalog online", "ok", settings["catalog_url"])
    except Exception as e:
        add("System", "Katalog online", "warnung", f"Nicht erreichbar ({e}). Installierte Tools laufen trotzdem.")

    # Pfade
    for key, (label, _, must) in core.PATH_KEYS.items():
        p = settings.path(key)
        if key in ("fl_exe", "ableton_exe", "python310"):
            if p and os.path.isfile(p):
                add("Programme", label, "ok", p)
            else:
                found = FINDERS[key]()
                if found:
                    add("Programme", label, "warnung", f"Gefunden, aber nicht eingetragen: {found}", ("pfad_setzen", key, found))
                else:
                    add("Programme", label, "warnung" if key != "python310" else "warnung",
                        "Nicht gefunden – nur nötig für Tools, die es brauchen.", ("pfad_waehlen", key))
            continue
        if not p:
            add("Pfade", label, "fehler" if must else "warnung", "Nicht eingestellt", ("pfad_waehlen", key)); continue
        if key == "vst3_dir":
            if os.path.isdir(p):
                add("Pfade", label, "ok", p + ("" if _writable(p) else "  (Schreiben braucht Adminrechte – Hub fragt dann nach)"))
            else:
                add("Pfade", label, "fehler", f"Ordner fehlt: {p}", ("pfad_waehlen", key))
            continue
        if key in ("fl_user_dir", "ableton_lib"):
            add("Pfade", label, "ok" if os.path.isdir(p) else "warnung", p if os.path.isdir(p) else f"Nicht vorhanden: {p}",
                None if os.path.isdir(p) else ("pfad_waehlen", key))
            continue
        if _writable(p):
            gb = installer.free_gb(p)
            add("Pfade", label, "ok" if gb > 5 else "warnung", f"{p}  –  {gb:.1f} GB frei")
        else:
            add("Pfade", label, "fehler", f"Kein Schreibzugriff: {p}", ("pfad_waehlen", key))

    # pip-Zwischenspeicher (kann mehrere GB groß werden)
    pc = os.path.join(core.LOCAL, "pip", "cache")
    if os.path.isdir(pc):
        try:
            size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(pc) for f in fs) / 1e9
            if size > 0.5:
                add("System", "pip-Zwischenspeicher", "warnung" if size > 2 else "ok",
                    f"{size:.1f} GB in {pc} – nur Download-Reste, freigeben mit SPEICHER_FREIGEBEN_pip.bat im Hub-Projektordner")
        except Exception:
            pass

    # Installierte Tools
    inst = core.load_installed()
    if not inst:
        add("Tools", "Installierte Tools", "ok", "Noch keine installiert")
    for tid, info in inst.items():
        v = installer.verify(tid, info)
        if v.get("fehler"):
            add("Tools", info.get("name", tid), "fehler", v["fehler"], ("neu_installieren", tid))
            continue
        if v.get("extern"):
            add("Tools", f"{info.get('name', tid)} v{info['version']}", "ok" if v["ok"] else "fehler",
                ("Eigener Ordner (vom Hub nur gestartet): " if v["ok"] else "Startdatei fehlt in: ") + info["ordner"])
            continue
        probs = []
        if v["fehlend"]: probs.append(f"{len(v['fehlend'])} Datei(en) fehlen")
        if v["geaendert"]: probs.append(f"{len(v['geaendert'])} geändert")
        if v["vst3_fehlend"]: probs.append(f"VST3 fehlt: {', '.join(v['vst3_fehlend'])}")
        if v["vst3_geaendert"]: probs.append(f"VST3 geändert: {', '.join(v['vst3_geaendert'])}")
        if probs:
            st = "fehler" if v["fehlend"] or v["vst3_fehlend"] else "warnung"
            add("Tools", f"{info.get('name', tid)} v{info['version']}", st, "; ".join(probs), ("reparieren", tid))
        else:
            add("Tools", f"{info.get('name', tid)} v{info['version']}", "ok", f"{len(v['ok'])} Dateien geprüft – alles intakt")
        if catalog_data:
            t = next((t for t in catalog_data["tools"] if t["id"] == tid), None)
            for req in (t or {}).get("requires", []):
                if req.get("type") == "python" and not (settings.path("python310") or find_python310()):
                    add("Tools", info.get("name", tid), "warnung", "Braucht Python 3.10 – nicht gefunden. Die Tool-Installation bietet es an.")
    log.info("Diagnose: %d ok, %d Warnungen, %d Fehler", *(sum(1 for x in out if x["status"] == s) for s in ("ok", "warnung", "fehler")))
    return out


def report_text(results):
    sym = {"ok": "[OK]   ", "warnung": "[WARN] ", "fehler": "[FEHLER]"}
    lines = [f"{core.APP_NAME} v{core.VERSION} – Diagnose", ""]
    for r in results:
        lines.append(f"{sym[r['status']]} {r['bereich']} / {r['name']}: {r['text']}")
    return "\r\n".join(lines)
