"""Download, Installation, Prüfung, Reparatur, Deinstallation.

Schutzregeln:
- Jede Version kommt in einen eigenen Ordner <id>-v<version>; nichts wird überschrieben.
- Deinstallieren/Reparieren fasst nur Dateien an, die laut Installationsliste vom Hub stammen
  UND unverändert sind (Prüfsumme). Geänderte oder fremde Dateien bleiben liegen und werden gemeldet.
- VST3-Bundles mit gleichem Namen, aber anderem Inhalt werden nie überschrieben.
"""
import os, io, json, time, shutil, hashlib, zipfile, tempfile, subprocess, urllib.request
import core, catalog
from core import log

MANIFEST = "RE-F_Hub_Installation.json"     # sichtbare Datei im Tool-Ordner


class Cancelled(Exception):
    pass


def sha256_file(p, chunk=1 << 20):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def free_gb(path):
    p = path
    while p and not os.path.exists(p):
        p = os.path.dirname(p)
    try:
        return shutil.disk_usage(p or ".").free / 1e9
    except Exception:
        return -1


# ---------------- Download ----------------
def download(tool, settings, progress=None, cancel=lambda: False):
    """-> Pfad der geprüften ZIP im Zwischenspeicher."""
    pkg = tool["package"]
    url = catalog.resolve(tool.get("_base") or settings["catalog_url"], pkg["url"])
    cache = settings.path("cache_dir")
    os.makedirs(cache, exist_ok=True)
    name = pkg.get("file") or f"{tool['id']}-v{tool['version']}.zip"
    dest = os.path.join(cache, name)
    want = (pkg.get("sha256") or "").lower()
    if os.path.isfile(dest) and want and sha256_file(dest) == want:
        log.info("Paket schon im Zwischenspeicher: %s", dest)
        return dest
    base = tool.get("_base") or settings["catalog_url"]
    if not base.startswith(("http://", "https://")):
        # Testmodus mit lokalem Katalog: Paket aus <Projekt>\dist\releases nehmen, falls vorhanden
        root = os.path.dirname(os.path.dirname(base))
        local = next((c for c in (os.path.join(root, "pakete", name), os.path.join(root, "dist", "releases", name))
                      if os.path.isfile(c)), "")
        if local:
            log.info("Testmodus: lokales Paket %s", local)
            url = local
    size = pkg.get("size") or 0
    if size and free_gb(cache) * 1e9 < size * 1.2:
        raise RuntimeError(f"Zu wenig Speicherplatz in {cache}")
    tmp = dest + ".teil"
    log.info("Lade %s -> %s", url, dest)
    if url.startswith(("http://", "https://")):
        req = urllib.request.Request(url, headers=catalog.UA)
        with urllib.request.urlopen(req, timeout=30) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or size or 0)
            got, t0 = 0, time.time()
            while True:
                if cancel():
                    f.close(); os.remove(tmp); raise Cancelled()
                b = r.read(1 << 16)
                if not b:
                    break
                f.write(b); got += len(b)
                if progress:
                    sp = got / max(0.1, time.time() - t0) / 1e6
                    progress(int(got * 100 / total) if total else -1,
                             f"Lade {tool['name']}: {got/1e6:.1f}/{total/1e6:.1f} MB ({sp:.1f} MB/s)" if total
                             else f"Lade {tool['name']}: {got/1e6:.1f} MB")
    else:
        shutil.copyfile(url, tmp)
    if want:
        got_h = sha256_file(tmp)
        if got_h != want:
            os.remove(tmp)
            raise RuntimeError(f"Prüfsumme falsch – Download beschädigt oder verändert.\nerwartet {want[:16]}…\nerhalten {got_h[:16]}…")
    os.replace(tmp, dest)
    return dest


def _safe_members(z, root):
    root = os.path.abspath(root)
    for m in z.infolist():
        target = os.path.abspath(os.path.join(root, m.filename))
        if not (target == root or target.startswith(root + os.sep)):
            raise RuntimeError(f"Unsicherer Pfad im Paket: {m.filename}")
        yield m


def _strip_prefix(names):
    """Hat die ZIP genau einen Oberordner? Dann diesen weglassen."""
    tops = {n.split("/")[0] for n in names if n.strip("/")}
    return (tops.pop() + "/") if len(tops) == 1 and all("/" in n or n.endswith("/") for n in names) else ""


def target_dir(tool, settings, version=None):
    return os.path.join(settings.path("tools_dir"), f"{tool['id']}-v{version or tool['version']}")


# ---------------- Installation ----------------
def install(tool, settings, progress=None, cancel=lambda: False, ask=None):
    """ask(frage, text) -> bool für Rückfragen (z. B. VST3 überschreiben). Gibt Installationsinfo zurück."""
    p = progress or (lambda *a: None)
    need = float(tool.get("platz_gb") or 0)
    if need:
        free = free_gb(settings.path("tools_dir"))
        if 0 <= free < need:
            raise RuntimeError(
                f"Zu wenig Speicherplatz für {tool['name']}: gebraucht ca. {need:.0f} GB, frei nur {free:.1f} GB\n"
                f"auf dem Laufwerk von {settings.path('tools_dir')}.\n\n"
                "Lösungen:\n• Platz schaffen (z. B. pip-Zwischenspeicher leeren, siehe Fehlersuche)\n"
                "• Einstellungen › Installationsordner auf ein anderes Laufwerk legen\n"
                "• Ist das Tool schon woanders installiert: ⋯ › Vorhandene Installation verwenden")
    zpath = download(tool, settings, lambda v, t: p(-1 if v is None or v < 0 else int(v * 0.7), t), cancel)
    dest = target_dir(tool, settings)
    if os.path.exists(dest) and os.listdir(dest):
        man = os.path.join(dest, MANIFEST)
        if os.path.isfile(man):
            log.info("%s schon vorhanden -> prüfen/reparieren und neu eintragen", dest)
            res = repair(tool, settings, progress, cancel, folder=dest)
            info = _read_manifest(dest)
            inst = core.load_installed()
            inst[tool["id"]] = {k: v for k, v in info.items() if k != "dateien"}
            core.save_installed(inst)
            return info
        raise RuntimeError(f"Zielordner existiert schon und stammt nicht vom Hub:\n{dest}\nBitte anderen Installationsordner wählen.")
    p(70, "Entpacke …")
    files = {}
    tmpdir = dest + ".entpacken"
    if os.path.exists(tmpdir):
        shutil.rmtree(tmpdir)            # eigener Zwischenordner vom Abbruch
    os.makedirs(tmpdir)
    with zipfile.ZipFile(zpath) as z:
        pre = _strip_prefix(z.namelist())
        mem = [m for m in _safe_members(z, tmpdir) if not m.is_dir()]
        for i, m in enumerate(mem):
            if cancel():
                shutil.rmtree(tmpdir, ignore_errors=True); raise Cancelled()
            rel = m.filename[len(pre):] if pre and m.filename.startswith(pre) else m.filename
            if not rel:
                continue
            out = os.path.join(tmpdir, rel)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with z.open(m) as s, open(out, "wb") as d:
                shutil.copyfileobj(s, d)
            files[rel.replace("\\", "/")] = sha256_file(out)
            if i % 10 == 0:
                p(70 + int(i * 25 / max(1, len(mem))), f"Entpacke {rel}")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    os.replace(tmpdir, dest)
    info = {"id": tool["id"], "name": tool["name"], "version": tool["version"], "ordner": dest,
            "zeit": time.strftime("%Y-%m-%d %H:%M"), "dateien": files, "vst3": {}, "hub": core.VERSION,
            "start": tool.get("start"), "typ": tool["type"], "cache_dirs": tool.get("cache_dirs", [])}

    if tool["type"] == "vst3":
        p(96, "Kopiere VST3 …")
        info["vst3"] = install_vst3(tool, dest, settings, ask)
    core.write_json(os.path.join(dest, MANIFEST), info)

    inst = core.load_installed()
    old = inst.get(tool["id"])
    rec = {k: v for k, v in info.items() if k != "dateien"}
    if old and old.get("ordner") != dest:
        info["vorher"] = old.get("ordner")        # alte Version bleibt liegen
        alt = [a for a in old.get("alte_versionen", []) if os.path.isdir(a.get("ordner", ""))]
        if os.path.isdir(old["ordner"]) and not old.get("extern"):
            alt.append({"version": old["version"], "ordner": old["ordner"]})
        rec["alte_versionen"] = alt
        rec["verknuepfungen"] = old.get("verknuepfungen", [])
        rec["shortcut_icon"] = old.get("shortcut_icon")
    inst[tool["id"]] = rec
    core.save_installed(inst)
    # Desktop-Verknüpfungen auf die neue Version umstellen
    for lnk in rec.get("verknuepfungen", []):
        if os.path.isfile(lnk) and rec.get("start"):
            try:
                create_shortcut(tool["id"], tool["name"], rec.get("shortcut_icon"), lnk=lnk)
                info.setdefault("verknuepfung_neu", []).append(lnk)
            except Exception as e:
                log.warning("Verknüpfung %s nicht umgestellt: %s", lnk, e)
    p(100, f"{tool['name']} v{tool['version']} installiert")
    if tool.get("setup"):
        run_script(dest, tool["setup"])
    return info


def install_vst3(tool, dest, settings, ask=None):
    """Kopiert *.vst3-Bundles aus dem Paket (Ordner VST3/ oder laut Katalog) in den VST3-Ordner."""
    vdir = settings.path("vst3_dir")
    if tool.get("vst3_subdir"):                    # z. B. VST3\REF-MixMastering-v1 (wie der eigene Installer)
        vdir = os.path.join(vdir, tool["vst3_subdir"])
    names = tool.get("vst3") or []
    bundles = []
    for root, dirs, _ in os.walk(dest):
        for d in list(dirs):
            if d.lower().endswith(".vst3"):
                if not names or d in names:
                    bundles.append(os.path.join(root, d))
                dirs.remove(d)
    done = {}
    plan = []
    for b in bundles:
        name = os.path.basename(b)
        target = os.path.join(vdir, name)
        h = _tree_hash(b)
        if os.path.exists(target):
            if _tree_hash(target) == h:
                done[name] = {"ziel": target, "hash": h, "schon_da": True}
                continue
            if not (ask and ask("VST3 schon vorhanden",
                                f"„{name}“ existiert im VST3-Ordner mit anderem Inhalt.\n"
                                f"Es wird NICHT überschrieben. Neue Version stattdessen als „{name[:-5]} (Hub {tool['version']}).vst3“ ablegen?")):
                log.warning("VST3 übersprungen (anderer Inhalt vorhanden): %s", target)
                continue
            target = os.path.join(vdir, f"{name[:-5]} (Hub {tool['version']}).vst3")
        plan.append((b, target, h))
    if plan:
        try:
            for b, t, h in plan:
                os.makedirs(os.path.dirname(t), exist_ok=True)
                shutil.copytree(b, t)
                done[os.path.basename(t)] = {"ziel": t, "hash": h}
        except PermissionError:
            log.info("VST3-Ordner braucht Adminrechte -> erhöhtes Kopieren")
            _elevated_copy([(b, t) for b, t, _ in plan if not os.path.exists(t)])
            for b, t, h in plan:
                if os.path.exists(t):
                    done[os.path.basename(t)] = {"ziel": t, "hash": h}
                else:
                    raise RuntimeError(f"VST3 konnte nicht kopiert werden (Adminrechte abgelehnt?): {t}")
    return done


def _tree_hash(d):
    h = hashlib.sha256()
    for root, dirs, files in sorted(os.walk(d)):
        dirs.sort()
        for f in sorted(files):
            fp = os.path.join(root, f)
            h.update(os.path.relpath(fp, d).replace("\\", "/").encode())
            h.update(sha256_file(fp).encode())
    return h.hexdigest()


def _elevated_copy(pairs):
    """Kopiert per PowerShell mit UAC-Abfrage (nur neue Ziele, -Recurse, kein Überschreiben)."""
    if not pairs:
        return
    lines = [f"New-Item -ItemType Directory -Force -Path '{os.path.dirname(t)}' | Out-Null; "
             f"Copy-Item -LiteralPath '{s}' -Destination '{t}' -Recurse" for s, t in pairs if "'" not in s + t]
    script = os.path.join(tempfile.gettempdir(), "refhub_vst3_copy.ps1")
    with open(script, "w", encoding="utf-8-sig") as f:
        f.write("\r\n".join(lines))
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','{script}'"],
                   check=False)


# ---------------- Prüfen / Reparieren ----------------
def verify(tool_id, info=None):
    """-> dict fehlend/geaendert/ok (Listen relativer Pfade) + vst3-Status."""
    inst = info or core.load_installed().get(tool_id)
    if not inst:
        return {"fehler": "nicht installiert"}
    if inst.get("extern"):
        start = os.path.join(inst["ordner"], inst.get("start") or "")
        return {"extern": True, "ok": [inst.get("start")] if os.path.exists(start) else [],
                "fehlend": [] if os.path.exists(start) else [inst.get("start")],
                "geaendert": [], "vst3_fehlend": [], "vst3_geaendert": []}
    d = inst["ordner"]
    man = _read_manifest(d)
    if man is None:
        return {"fehler": f"Installationsliste fehlt in {d}"}
    res = {"ok": [], "fehlend": [], "geaendert": [], "vst3_fehlend": [], "vst3_geaendert": []}
    for rel, h in man["dateien"].items():
        fp = os.path.join(d, rel)
        if not os.path.isfile(fp):
            res["fehlend"].append(rel)
        elif sha256_file(fp) != h:
            res["geaendert"].append(rel)
        else:
            res["ok"].append(rel)
    for name, v in man.get("vst3", {}).items():
        if not os.path.isdir(v["ziel"]):
            res["vst3_fehlend"].append(name)
        elif _tree_hash(v["ziel"]) != v["hash"]:
            res["vst3_geaendert"].append(name)
    return res


def _read_manifest(d):
    try:
        with open(os.path.join(d, MANIFEST), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def repair(tool, settings, progress=None, cancel=lambda: False, restore_changed=False, folder=None):
    """Fehlende Dateien aus dem Paket zurückholen. Geänderte nur mit restore_changed (alte Fassung wird als .alt gesichert)."""
    p = progress or (lambda *a: None)
    inst = core.load_installed().get(tool["id"])
    if inst and inst.get("extern") and not folder:
        raise RuntimeError("Eigener Ordner – den repariert der Hub nicht. Bei StemSplitter: INSTALL_StemSplitter.bat im Ordner starten.")
    d = folder or (inst or {}).get("ordner") or target_dir(tool, settings)
    man = _read_manifest(d)
    if man is None:
        raise RuntimeError("Installationsliste fehlt – bitte neu installieren.")
    if man["version"] != tool["version"]:
        tool = dict(tool, version=man["version"])
        if not (tool.get("package") or {}).get("url"):
            raise RuntimeError("Paket dieser Version nicht mehr im Katalog.")
    v = verify(tool["id"], {"ordner": d})
    todo = v["fehlend"] + (v["geaendert"] if restore_changed else [])
    if todo:
        zpath = download(tool, settings, p, cancel)
        with zipfile.ZipFile(zpath) as z:
            pre = _strip_prefix(z.namelist())
            for rel in todo:
                out = os.path.join(d, rel)
                if os.path.exists(out):
                    shutil.copy2(out, out + ".alt")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with z.open(pre + rel) as s, open(out, "wb") as f:
                    shutil.copyfileobj(s, f)
    if v["vst3_fehlend"] and tool["type"] == "vst3":
        man["vst3"].update(install_vst3(tool, d, settings))
        core.write_json(os.path.join(d, MANIFEST), man)
    p(100, f"Repariert: {len(todo)} Datei(en)" + (f", {len(v['geaendert'])} geänderte gelassen" if v["geaendert"] and not restore_changed else ""))
    return {"repariert": todo, "gelassen": [] if restore_changed else v["geaendert"]}


# ---------------- Deinstallation ----------------
def uninstall_plan(tool_id, cache_dirs=()):
    """Was würde gelöscht? -> dict loeschen/behalten (nur vom Hub installierte, unveränderte Dateien)."""
    inst = core.load_installed().get(tool_id)
    if not inst:
        raise RuntimeError("nicht installiert")
    if inst.get("extern"):
        raise RuntimeError("Dieser Ordner wird nicht vom Hub verwaltet – dort wird nichts gelöscht. Nur „Aus Hub austragen“ ist möglich.")
    d = inst["ordner"]
    man = _read_manifest(d) or {"dateien": {}, "vst3": {}}
    v = verify(tool_id, inst)
    known = set(man["dateien"])
    caches = [os.path.join(d, c) for c in (cache_dirs or man.get("cache_dirs") or []) if os.path.isdir(os.path.join(d, c))]
    extra = []
    for root, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if os.path.join(root, x) not in caches]
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), d).replace("\\", "/")
            if rel not in known and rel != MANIFEST:
                extra.append(rel)
    vst_del = [n for n in man.get("vst3", {}) if n not in v.get("vst3_geaendert", []) and n not in v.get("vst3_fehlend", [])
               and not man["vst3"][n].get("schon_da")]
    return {"ordner": d, "loeschen": v.get("ok", []), "behalten": v.get("geaendert", []) + extra,
            "vst3_loeschen": [man["vst3"][n]["ziel"] for n in vst_del], "cache_loeschen": caches,
            "verknuepfungen": [l for l in inst.get("verknuepfungen", []) if l.lower().endswith(".lnk") and os.path.isfile(l)]}


def uninstall(tool_id, plan):
    d = plan["ordner"]
    for l in plan.get("verknuepfungen", []):
        try:
            os.remove(l)                  # nur vom Hub angelegte .lnk (in installiert.json vermerkt)
        except FileNotFoundError:
            pass
    for rel in plan["loeschen"]:
        try:
            os.remove(os.path.join(d, rel))
        except FileNotFoundError:
            pass
    for c in plan.get("cache_loeschen", []):
        if os.path.commonpath([os.path.abspath(c), os.path.abspath(d)]) == os.path.abspath(d):
            shutil.rmtree(c, ignore_errors=True)      # nur vom Tool erzeugte Zwischendaten (z. B. .venv, models)
    for t in plan["vst3_loeschen"]:
        try:
            shutil.rmtree(t)
        except PermissionError:
            _elevated_remove(t)
    if not plan["behalten"]:
        try:
            os.remove(os.path.join(d, MANIFEST))
        except FileNotFoundError:
            pass
    # leere Ordner von unten nach oben entfernen
    for root, dirs, files in sorted(os.walk(d), key=lambda x: -len(x[0])):
        if not os.listdir(root):
            os.rmdir(root)
    inst = core.load_installed()
    inst.pop(tool_id, None)
    core.save_installed(inst)
    log.info("Deinstalliert %s, behalten: %s", tool_id, plan["behalten"])


def _elevated_remove(t):
    if "'" in t or not t.lower().endswith(".vst3"):
        return
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Start-Process powershell -Verb RunAs -Wait -ArgumentList '-NoProfile','-Command',\"Remove-Item -LiteralPath '{t}' -Recurse\""],
                   check=False)


# ---------------- Starten ----------------
def run_script(folder, rel):
    p = os.path.join(folder, rel)
    if not os.path.exists(p):
        raise RuntimeError(f"Startdatei fehlt: {p}")
    log.info("Starte %s", p)
    if os.name == "nt":
        os.startfile(p)                    # .bat/.exe/.html mit Standardprogramm
    else:
        subprocess.Popen(["xdg-open", p])


def start(tool_id):
    inst = core.load_installed().get(tool_id)
    if not inst:
        raise RuntimeError("nicht installiert")
    man = _read_manifest(inst["ordner"]) or {}
    start_rel = inst.get("start") or man.get("start")
    if not start_rel:
        raise RuntimeError("Für dieses Tool ist keine Startdatei hinterlegt.")
    run_script(inst["ordner"], start_rel)


# ---------------- Desktop-Verknüpfung ----------------
def desktop_dir():
    """Echter Desktop-Ordner (auch wenn er per OneDrive umgeleitet ist)."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(520)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) == 0 and buf.value:
            return buf.value
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def shortcut_path(tool_name):
    safe = "".join(c if c.isalnum() or c in " -_." else "-" for c in tool_name.replace("RE:F", "RE-F")).strip()
    return os.path.join(desktop_dir(), f"RE-F {safe}.lnk" if not safe.startswith("RE-F") else f"{safe}.lnk")


def create_shortcut(tool_id, tool_name, icon=None, lnk=None):
    """Legt eine normale .lnk-Verknüpfung auf den Desktop, die auf die Startdatei des Tools zeigt."""
    inst = core.load_installed().get(tool_id)
    if not inst:
        raise RuntimeError("Tool ist nicht installiert.")
    man = _read_manifest(inst["ordner"]) or {}
    start_rel = inst.get("start") or man.get("start")
    if not start_rel:
        raise RuntimeError("Dieses Tool hat keine Startdatei (z. B. VST-Plugins starten in FL Studio).")
    target = os.path.join(inst["ordner"], start_rel)
    if not os.path.exists(target):
        raise RuntimeError(f"Startdatei fehlt: {target}\nTipp: Prüfen & Reparieren.")
    lnk = lnk or shortcut_path(tool_name)
    q = lambda v: "'" + str(v).replace("'", "''") + "'"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(lnk)});"
          f"$s.TargetPath={q(target)};$s.WorkingDirectory={q(os.path.dirname(target))};"
          f"$s.Description={q(tool_name + ' v' + inst['version'] + ' – RE:F')};"
          + (f"$s.IconLocation={q(icon + ',0')};" if icon and os.path.isfile(icon) else "")
          + "$s.Save()")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                       capture_output=True, text=True, timeout=30,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not os.path.isfile(lnk):
        raise RuntimeError("Verknüpfung konnte nicht angelegt werden.\n" + (r.stderr or r.stdout)[-400:])
    allinst = core.load_installed()
    rec = allinst.get(tool_id, {})
    rec["verknuepfungen"] = sorted(set(rec.get("verknuepfungen", [])) | {lnk})
    if icon:
        rec["shortcut_icon"] = icon
    allinst[tool_id] = rec
    core.save_installed(allinst)
    log.info("Desktop-Verknüpfung: %s -> %s", lnk, target)
    return lnk


# ---------------- Ältere Versionen ----------------
def old_version_plan(tool_id, folder):
    """Plan zum Entfernen einer ÄLTEREN Version: nur Dateien aus deren Installationsliste, die unverändert sind.
    VST3-Plugins und Verknüpfungen werden dabei NIE angefasst (die gehören zur aktuellen Version)."""
    man = _read_manifest(folder)
    if man is None:
        raise RuntimeError(f"Keine Installationsliste in {folder} – bitte von Hand prüfen.")
    loeschen, behalten = [], []
    known = man.get("dateien", {})
    for rel, h in known.items():
        fp = os.path.join(folder, rel)
        if os.path.isfile(fp):
            (loeschen if sha256_file(fp) == h else behalten).append(rel)
    caches = [os.path.join(folder, c) for c in man.get("cache_dirs") or [] if os.path.isdir(os.path.join(folder, c))]
    for root, dirs, files in os.walk(folder):
        dirs[:] = [x for x in dirs if os.path.join(root, x) not in caches]
        for f in files:
            rel = os.path.relpath(os.path.join(root, f), folder).replace("\\", "/")
            if rel not in known and rel != MANIFEST:
                behalten.append(rel)
    return {"ordner": folder, "version": man.get("version"), "loeschen": loeschen, "behalten": behalten,
            "cache_loeschen": caches, "vst3_loeschen": [], "verknuepfungen": []}


def remove_old_version(tool_id, plan):
    d = plan["ordner"]
    cur = core.load_installed().get(tool_id, {})
    if os.path.abspath(d) == os.path.abspath(cur.get("ordner", "")):
        raise RuntimeError("Das ist die aktuelle Version – dafür „Deinstallieren“ benutzen.")
    for rel in plan["loeschen"]:
        try:
            os.remove(os.path.join(d, rel))
        except FileNotFoundError:
            pass
    for c in plan["cache_loeschen"]:
        if os.path.commonpath([os.path.abspath(c), os.path.abspath(d)]) == os.path.abspath(d):
            shutil.rmtree(c, ignore_errors=True)
    if not plan["behalten"]:
        try:
            os.remove(os.path.join(d, MANIFEST))
        except FileNotFoundError:
            pass
    for root, dirs, files in sorted(os.walk(d), key=lambda x: -len(x[0])):
        if not os.listdir(root):
            os.rmdir(root)
    inst = core.load_installed()
    if tool_id in inst:
        inst[tool_id]["alte_versionen"] = [a for a in inst[tool_id].get("alte_versionen", [])
                                           if os.path.abspath(a["ordner"]) != os.path.abspath(d) or os.path.isdir(d) and plan["behalten"]]
        core.save_installed(inst)
    log.info("Alte Version entfernt: %s (behalten: %d)", d, len(plan["behalten"]))


# ---------------- Vorhandene Installation übernehmen ----------------
def detect_version(folder):
    """Version aus app/core.py (VERSION = "x") oder erster Zeile der CHANGELOG.txt."""
    import re
    for rel in ("app/core.py", "hub/core.py", "core.py"):
        fp = os.path.join(folder, rel)
        if os.path.isfile(fp):
            m = re.search(r'VERSION\s*=\s*["\']([0-9][0-9.]*)', open(fp, encoding="utf-8", errors="replace").read())
            if m:
                return m.group(1)
    fp = os.path.join(folder, "CHANGELOG.txt")
    if os.path.isfile(fp):
        m = re.search(r"v?([0-9]+\.[0-9]+(?:\.[0-9]+)?)", open(fp, encoding="utf-8", errors="replace").read(400))
        if m:
            return m.group(1)
    return "0"


def find_start(folder, start_rel):
    """Startdatei im gewählten Ordner oder eine Ebene tiefer suchen (ZIP-Entpacken legt oft einen Unterordner an)."""
    if os.path.isfile(os.path.join(folder, start_rel)):
        return folder
    for d in sorted(os.listdir(folder)):
        sub = os.path.join(folder, d)
        if os.path.isdir(sub) and os.path.isfile(os.path.join(sub, start_rel)):
            return sub
    return None


def adopt(tool, folder):
    """Bereits vorhandenen Tool-Ordner im Hub eintragen. Der Hub schreibt NICHTS in diesen Ordner
    und löscht dort nie etwas ('Aus Hub entfernen' trägt ihn nur wieder aus)."""
    if not tool.get("start"):
        raise RuntimeError("Für dieses Tool kann keine vorhandene Installation übernommen werden.")
    real = find_start(folder, tool["start"])
    if not real:
        raise RuntimeError(f"In diesem Ordner fehlt die Startdatei „{tool['start']}“.\nBitte den Ordner wählen, in dem sie liegt.")
    inst = core.load_installed()
    old = inst.get(tool["id"])
    rec = {"id": tool["id"], "name": tool["name"], "version": detect_version(real), "ordner": real,
           "start": tool["start"], "typ": tool["type"], "extern": True, "zeit": time.strftime("%Y-%m-%d %H:%M"),
           "hub": core.VERSION}
    if old:
        rec["verknuepfungen"] = old.get("verknuepfungen", [])
        if not old.get("extern") and os.path.isdir(old.get("ordner", "")):
            rec["alte_versionen"] = old.get("alte_versionen", []) + [{"version": old["version"], "ordner": old["ordner"]}]
    inst[tool["id"]] = rec
    core.save_installed(inst)
    log.info("Vorhandene Installation übernommen: %s -> %s (v%s)", tool["id"], real, rec["version"])
    return rec


def unregister(tool_id):
    """Nur aus der Hub-Liste austragen – keine Datei wird angefasst."""
    inst = core.load_installed()
    inst.pop(tool_id, None)
    core.save_installed(inst)
