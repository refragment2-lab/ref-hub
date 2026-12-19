"""Release für ein Tool bauen: saubere ZIP + Prüfsumme + Katalog-Eintrag aktualisieren.

Beispiele:
  python make_release.py --id stemsplitter --name StemSplitter --version 1.0.1 --src "C:\\...\\StemSplitter-v1" ^
      --type portable --start START_StemSplitter.bat --setup INSTALL_StemSplitter.bat --daw fl --category Tool ^
      --summary "WAV/MP3 in Stems + MIDI für FL Studio" --requires python3.10

  python make_release.py --id kickbasslink --name KickBassLink --version 2.0.0 --src "C:\\...\\KickBassLink-v2" ^
      --type vst3 --vst3-from build --docs LIESMICH.txt CHANGELOG.txt --daw fl ableton --category VST

Danach: in GitHub Desktop Commit + Push – die ZIP liegt im Ordner pakete/, catalog.json ist schon angepasst.
(ZIPs über 90 MB gehen so nicht – dafür --upload mit dem Programm 'gh' als GitHub-Release.)
"""
import os, sys, json, zipfile, hashlib, argparse, fnmatch, subprocess, shutil, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CATALOG = os.path.join(ROOT, "catalog", "catalog.json")
OUTDIR = os.path.join(ROOT, "pakete")          # wird mit GitHub Desktop hochgeladen – kein Release nötig
REPO = "refragment2-lab/ref-hub"
EXCLUDE = [".venv*", "build", "__pycache__", "models", "Ausgabe", "*_log.txt", ".git", "*.zip", "*.pyc",
           "WEITERMACHEN.md", "Tests", "*.teil", "dist"]


def excluded(rel):
    parts = rel.replace("\\", "/").split("/")
    return any(fnmatch.fnmatch(p, pat) for p in parts for pat in EXCLUDE)


def newest_vst3(base):
    """Sucht *.vst3-Bundles (Ordner) unter base, pro Name das neueste."""
    found = {}
    for root, dirs, _ in os.walk(base):
        for d in list(dirs):
            if d.lower().endswith(".vst3"):
                p = os.path.join(root, d)
                if d not in found or os.path.getmtime(p) > os.path.getmtime(found[d]):
                    found[d] = p
                dirs.remove(d)
    return found


def build_zip(a):
    os.makedirs(OUTDIR, exist_ok=True)
    top = f"{a.name.replace(' ', '-')}-v{a.version}"
    zpath = os.path.join(OUTDIR, top + ".zip")
    if os.path.exists(zpath):
        sys.exit(f"Gibt es schon: {zpath}\nNeue Versionsnummer wählen (alte Releases werden nie überschrieben).")
    n = 0
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        if a.type == "vst3":
            vb = newest_vst3(os.path.join(a.src, a.vst3_from))
            if not vb:
                sys.exit(f"Keine .vst3 unter {os.path.join(a.src, a.vst3_from)} gefunden – erst build.bat ausführen.")
            for name, p in vb.items():
                for root, _, files in os.walk(p):
                    for f in files:
                        fp = os.path.join(root, f)
                        z.write(fp, f"{top}/VST3/{name}/{os.path.relpath(fp, p)}"); n += 1
            for doc in a.docs:
                fp = os.path.join(a.src, doc)
                if os.path.isfile(fp):
                    z.write(fp, f"{top}/{doc}"); n += 1
        else:
            for root, dirs, files in os.walk(a.src):
                dirs[:] = [d for d in dirs if not excluded(os.path.relpath(os.path.join(root, d), a.src))]
                for f in files:
                    fp = os.path.join(root, f)
                    rel = os.path.relpath(fp, a.src)
                    if not excluded(rel):
                        z.write(fp, f"{top}/{rel}"); n += 1
    h = hashlib.sha256(open(zpath, "rb").read()).hexdigest()
    return zpath, h, os.path.getsize(zpath), n


def update_catalog(a, zpath, sha, size):
    with open(CATALOG, encoding="utf-8") as f:
        cat = json.load(f)
    tag = f"{a.id}-v{a.version}"
    fname = os.path.basename(zpath)
    entry = next((t for t in cat["tools"] if t["id"] == a.id), None)
    if entry is None:
        entry = {"id": a.id}; cat["tools"].append(entry)
    entry.update({"name": a.name, "version": a.version, "type": a.type,
                  "package": {"url": f"https://raw.githubusercontent.com/{REPO}/main/pakete/{fname}",
                              "file": fname, "sha256": sha, "size": size},
                  "released": datetime.date.today().isoformat()})
    for k in ("start", "setup", "summary", "category", "homepage", "changelog"):
        v = getattr(a, k, None)
        if v:
            entry[k] = v
    if a.daw:
        entry["daw"] = a.daw
    if a.requires == "python3.10":
        entry["requires"] = [{"type": "python", "version": "3.10"}]
    entry.setdefault("icon", f"icons/{a.id}.png")
    tmp = CATALOG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cat, f, indent=2, ensure_ascii=False)
    os.replace(tmp, CATALOG)
    return tag


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--id", required=True); ap.add_argument("--name", required=True)
    ap.add_argument("--version", required=True); ap.add_argument("--src", required=True)
    ap.add_argument("--type", choices=["portable", "vst3", "html"], default="portable")
    ap.add_argument("--start"); ap.add_argument("--setup"); ap.add_argument("--summary"); ap.add_argument("--category")
    ap.add_argument("--homepage"); ap.add_argument("--changelog")
    ap.add_argument("--daw", nargs="*", default=[]); ap.add_argument("--requires")
    ap.add_argument("--vst3-from", default="build"); ap.add_argument("--docs", nargs="*", default=["LIESMICH.txt", "CHANGELOG.txt"])
    ap.add_argument("--upload", action="store_true", help="mit gh direkt als GitHub-Release hochladen")
    a = ap.parse_args()
    if not os.path.isdir(a.src):
        sys.exit(f"Quellordner fehlt: {a.src}")
    if not a.changelog:
        cl = os.path.join(a.src, "CHANGELOG.txt")
        if os.path.isfile(cl):
            a.changelog = open(cl, encoding="utf-8", errors="replace").read().split("\n\n")[0].strip()[:1500]
    print(f"[1/3] Packe {a.name} v{a.version} …")
    zpath, sha, size, n = build_zip(a)
    print(f"      {n} Dateien, {size/1e6:.2f} MB  ->  {zpath}")
    if size > 90e6 and not a.upload:
        print("      ACHTUNG: über 90 MB – GitHub nimmt das im Projekt nicht an. Bitte mit --upload als Release hochladen.")
    print("[2/3] Aktualisiere catalog.json …")
    tag = update_catalog(a, zpath, sha, size)
    print(f"      Tag: {tag}   SHA256: {sha[:16]}…")
    if a.upload:
        if not shutil.which("gh"):
            sys.exit("Programm 'gh' fehlt – ZIP bitte von Hand bei GitHub hochladen (siehe VEROEFFENTLICHEN.txt).")
        print("[3/3] Lade zu GitHub hoch …")
        subprocess.run(["gh", "release", "create", tag, zpath, "--repo", REPO, "--title", f"{a.name} v{a.version}",
                        "--notes", a.changelog or a.summary or "", "--latest=false"], check=True)
        print("      Danach catalog.json committen und pushen (oder GitHub Desktop: Commit + Push).")
    else:
        print("[3/3] Fertig. Jetzt in GitHub Desktop: Summary eintippen › Commit to main › Push origin.")
        print("      Damit gehen ZIP (Ordner pakete) und catalog.json zusammen online – alle Hubs sehen das Update.")


if __name__ == "__main__":
    main()
