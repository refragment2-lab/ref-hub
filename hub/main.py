"""RE:F Hub – Startpunkt: Startbild, Hauptfenster, Aufträge."""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core
from core import log

from PySide6.QtCore import Qt, QTimer, QUrl, QLockFile, QDir
from PySide6.QtGui import QPainter, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QLabel, QPushButton, QHBoxLayout, QVBoxLayout,
                               QStackedWidget, QProgressBar, QButtonGroup, QMessageBox, QFileDialog)
import catalog, installer, diagnose
from ui_common import T, stylesheet, tinted, app_icon, Job
from ui_pages import LibraryPage, DiagnosePage, SettingsPage, AboutPage, DonateDialog, open_path, open_url

GITHUB = "https://github.com/refragment2-lab/ref-hub"
KOFI_FALLBACK = "https://ko-fi.com/"


# ======================= Startbild =======================
class Splash(QWidget):
    def __init__(self, settings):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.pm = tinted(core.asset("startlogo.png"), T.get("startlogo_tint"), 260)
        w = max(420, self.pm.width() + 80); self.resize(w, self.pm.height() + 110)
        scr = QApplication.primaryScreen().availableGeometry()
        self.move(scr.center() - self.rect().center())
        self.text = "Lade …"
        self.opacity = 0.0
        self.player = None
        if settings["startsound"] and T.get("startsound", True):
            self._sound()
        self.t = QTimer(self); self.t.timeout.connect(self._fade); self.t.start(30)

    def _sound(self):
        p = core.asset_any("startsound", (".wav", ".flac", ".mp3", ".ogg"))
        if not p:
            return
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            self.player, self.audio = QMediaPlayer(), QAudioOutput()
            self.player.setAudioOutput(self.audio); self.audio.setVolume(0.6)
            self.player.setSource(QUrl.fromLocalFile(p)); self.player.play()
        except Exception as e:
            log.info("Startsound nicht abspielbar: %s", e)

    def _fade(self):
        self.opacity = min(1.0, self.opacity + 0.06); self.update()
        if self.opacity >= 1: self.t.stop()

    def set_text(self, t):
        self.text = t; self.update()

    def mousePressEvent(self, e):
        self.hide()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setOpacity(self.opacity)
        p.setBrush(QColor(T["hintergrund"])); p.setPen(QColor(T["rahmen"]))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 18, 18)
        p.drawPixmap((self.width() - self.pm.width()) // 2, 24, self.pm)
        p.setPen(QColor(T["text_schwach"]))
        p.drawText(self.rect().adjusted(0, 0, 0, -18), Qt.AlignHCenter | Qt.AlignBottom, f"{core.APP_NAME} v{core.VERSION}  ·  {self.text}")


# ======================= Hauptfenster =======================
class Main(QMainWindow):
    def __init__(self, settings):
        super().__init__()
        self.s = settings
        self.catalog, self.job = None, None
        self.setWindowTitle(f"{core.APP_NAME}  v{core.VERSION}")
        self.setWindowIcon(app_icon()); self.resize(1180, 760); self.setMinimumSize(820, 560)
        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)

        side = QWidget(); side.setObjectName("side"); side.setFixedWidth(220); h.addWidget(side)
        sl = QVBoxLayout(side); sl.setContentsMargins(14, 18, 14, 14)
        logo = QLabel(); logo.setPixmap(tinted(core.asset("logo_titel.png"), T["logo_tint"], 90)); logo.setAlignment(Qt.AlignCenter)
        sl.addWidget(logo); sl.addSpacing(16)
        self.nav = QButtonGroup(self)
        body = QVBoxLayout(); bw = QWidget(); bw.setLayout(body); body.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.lib = LibraryPage(settings); self.diag = DiagnosePage(); self.sett = SettingsPage(settings)
        self.about = AboutPage([("GitHub", GITHUB)])
        for i, (txt, page) in enumerate((("▦  Bibliothek", self.lib), ("✚  Fehlersuche", self.diag),
                                         ("⚙  Einstellungen", self.sett), ("ⓘ  Über", self.about))):
            b = QPushButton(txt); b.setObjectName("nav"); b.setCheckable(True); b.setChecked(i == 0)
            b.clicked.connect(lambda _=False, i=i: self.stack.setCurrentIndex(i))
            self.nav.addButton(b, i); sl.addWidget(b); self.stack.addWidget(page)
        sl.addStretch(1)
        don = QPushButton("♥  Unterstützen"); don.setObjectName("primary"); don.clicked.connect(lambda: self.donate()); sl.addWidget(don)
        ver = QLabel(f"v{core.VERSION}"); ver.setObjectName("muted"); ver.setAlignment(Qt.AlignCenter); sl.addWidget(ver)

        body.addWidget(self.stack, 1)
        foot = QHBoxLayout(); foot.setContentsMargins(24, 4, 24, 12); body.addLayout(foot)
        self.status = QLabel("Bereit."); self.status.setObjectName("muted"); foot.addWidget(self.status, 1)
        self.bar = QProgressBar(); self.bar.setFixedWidth(260); self.bar.hide(); foot.addWidget(self.bar)
        self.stop = QPushButton("Abbrechen"); self.stop.hide(); self.stop.clicked.connect(self._cancel); foot.addWidget(self.stop)
        h.addWidget(bw, 1)

        self.lib.action.connect(self.on_action); self.lib.reload.connect(self.load_catalog)
        self.diag.run_btn.clicked.connect(self.run_diag); self.diag.fix.connect(self.on_fix)
        self.sett.changed.connect(self.load_catalog); self.about.donate.connect(lambda: self.donate())
        self.sc_f5 = QShortcut(QKeySequence("F5"), self); self.sc_f5.activated.connect(self.load_catalog)
        self.sc_find = QShortcut(QKeySequence("Ctrl+F"), self)
        self.sc_find.activated.connect(lambda: (self.stack.setCurrentIndex(0), self.nav.button(0).setChecked(True), self.lib.search.setFocus()))

    # ---------- Hintergrund-Aufträge ----------
    def busy(self):
        if self.job and self.job.isRunning():
            QMessageBox.information(self, "Bitte warten", "Es läuft gerade schon ein Auftrag.")
            return True
        return False

    def start_job(self, fn, title, on_done=None, cancellable=True):
        self.job = Job(fn, self)
        self.bar.setRange(0, 100); self.bar.setValue(0); self.bar.show(); self.stop.setVisible(cancellable)
        self.status.setText(title)
        self.job.progress.connect(self._prog)
        self.job.asked.connect(lambda t, x: self.job.answer(QMessageBox.question(self, t, x) == QMessageBox.Yes))
        self.job.done.connect(lambda r: (self._end(), on_done and on_done(r)))
        self.job.failed.connect(lambda m: (self._end(), self.status.setText("Fehler: " + m.splitlines()[0]),
                                           m != "Abgebrochen." and QMessageBox.warning(self, "Fehler", m + "\n\nDetails: Einstellungen › Logs öffnen")))
        self.job.start()

    def _prog(self, p, t):
        if p < 0: self.bar.setRange(0, 0)
        else: self.bar.setRange(0, 100); self.bar.setValue(p)
        self.status.setText(t)

    def _end(self):
        self.bar.hide(); self.stop.hide()

    def _cancel(self):
        if self.job: self.job.cancel(); self.status.setText("Breche ab …")

    # ---------- Katalog ----------
    def load_catalog(self, splash=None):
        def work(prog, cancel, ask):
            return catalog.load(self.s["catalog_url"])

        def done(res):
            self.catalog, src = res
            self.lib.set_catalog(self.catalog, src)
            self.status.setText(f"{len(self.catalog['tools'])} Tools im Katalog" + (" (offline)" if src != "online" else ""))
        if self.job and self.job.isRunning():
            return
        self.start_job(work, "Lade Katalog …", done, cancellable=False)
        self.job.failed.disconnect(); self.job.failed.connect(self._catalog_failed)

    def _catalog_failed(self, m):
        self._end()
        log.warning(m)
        local = core.find_local_catalog()
        self.status.setText("Tool-Liste nicht erreichbar.")
        self.lib.empty.setText(
            "Die Tool-Liste ist noch nicht online.\n"
            "Das ist normal, solange GitHub noch nicht eingerichtet ist (Wegweiser Schritt 11). "
            "Danach erscheinen die Tools hier automatisch.\n\n"
            + ("Zum Ausprobieren schon jetzt: Testmodus mit der Liste von deinem PC." if local else
               "Internet prüfen und mit F5 neu laden."))
        self.lib.local_btn.setVisible(bool(local))

    def tool(self, tid):
        return next((t for t in (self.catalog or {}).get("tools", []) if t["id"] == tid), None)

    def kofi(self):
        return ((self.catalog or {}).get("donate") or {}).get("kofi") or KOFI_FALLBACK

    def donate(self, context=""):
        DonateDialog(self, self.kofi(), context).exec()

    # ---------- Aktionen ----------
    def on_action(self, act, tid):
        t = self.tool(tid)
        try:
            if act == "install":
                self.install([t])
            elif act == "update_all":
                inst = core.load_installed()
                self.install([x for x in self.catalog["tools"] if catalog.tool_status(x, inst) == "update"])
            elif act == "start":
                installer.start(tid); self.status.setText(f"{t['name'] if t else tid} gestartet")
            elif act == "skip_update":
                inst = core.load_installed()
                if tid in inst and t:
                    inst[tid]["update_uebersprungen"] = t["version"]; core.save_installed(inst)
                    self.lib.render(); self.status.setText(f"Update v{t['version']} übersprungen – ein neueres wird wieder angezeigt.")
            elif act == "adopt":
                d = QFileDialog.getExistingDirectory(self, f"Ordner mit vorhandenem {t['name']} wählen", os.path.expanduser("~"))
                if d:
                    r = installer.adopt(t, os.path.normpath(d))
                    self.lib.render()
                    QMessageBox.information(self, t["name"], f"Übernommen: v{r['version']}\n{r['ordner']}\n\n"
                                            "Der Hub startet jetzt diesen Ordner. Er verändert und löscht dort nichts.")
            elif act == "unregister":
                if QMessageBox.question(self, t["name"] if t else tid, "Aus der Hub-Liste austragen?\nAlle Dateien im Ordner bleiben unverändert.") == QMessageBox.Yes:
                    installer.unregister(tid); self.lib.render()
            elif act == "remove_old":
                tool_id, folder = tid.split("|", 1)
                self.remove_old(tool_id, folder)
            elif act == "shortcut":
                self.shortcut(t or {"id": tid, "name": tid})
            elif act == "folder":
                open_path((core.load_installed().get(tid) or {}).get("ordner"))
            elif act == "repair":
                self.repair(t)
            elif act == "uninstall":
                self.uninstall(tid)
            elif act == "catalog_local":
                p = core.find_local_catalog()
                if p:
                    self.s["catalog_url"] = p; self.sett.load_values(); self.load_catalog()
            elif act == "catalog_online":
                self.s["catalog_url"] = core.DEFAULT_CATALOG; self.sett.load_values(); self.load_catalog()
            elif act == "changelog":
                QMessageBox.information(self, f"{t['name']} – Was ist neu?", t.get("changelog", ""))
        except Exception as e:
            log.error(traceback.format_exc()); QMessageBox.warning(self, "Fehler", str(e))

    def install(self, tools):
        if self.busy() or not tools:
            return
        inst = core.load_installed()
        for t in tools:
            i = inst.get(t["id"])
            if i and i.get("extern"):
                need = f" (braucht ca. {t['platz_gb']} GB)" if t.get("platz_gb") else ""
                if QMessageBox.question(self, "Aktualisieren", f"{t['name']} läuft gerade aus deinem eigenen Ordner:\n{i['ordner']}\n\n"
                                        f"Das Update installiert v{t['version']} komplett neu in den Hub-Ordner{need}.\n"
                                        "Dein eigener Ordner bleibt unverändert.\n\nTrotzdem aktualisieren?") != QMessageBox.Yes:
                    return
        if not self.s["spende_gefragt"]:
            self.s["spende_gefragt"] = True
            self.donate("Danke, dass du RE:F-Tools nutzt!")
        names = ", ".join(t["name"] for t in tools)

        def work(prog, cancel, ask):
            res = []
            for t in tools:
                def p2(v, txt, tid=t["id"]):
                    prog(v, txt)
                    self.job.toolprog.emit(tid, -1 if v is None else int(v), txt)
                p2(0, f"Lade {t['name']} …")
                res.append(installer.install(t, self.s, p2, cancel, ask))
            return res

        def done(res):
            self.lib.render()
            msg = "\n".join(f"✔ {r['name']} v{r['version']}  →  {r['ordner']}" for r in res)
            vst = [n for r in res for n in r.get("vst3", {})]
            if vst:
                msg += "\n\nVST3 im Plugin-Ordner: " + ", ".join(vst) + "\nIn FL Studio: Optionen › Plugin-Manager › Nach Plugins suchen."
            old = [r.get("vorher") for r in res if r.get("vorher")]
            if old:
                msg += ("\n\nDer Hub startet ab jetzt die neue Version. Die alte bleibt als Sicherung erhalten:\n" + "\n".join(old) +
                        "\n(Entfernen: ⋯ › Ältere Versionen)")
            lnks = [l for r in res for l in r.get("verknuepfung_neu", [])]
            if lnks:
                msg += "\n\nDesktop-Verknüpfung zeigt jetzt auf die neue Version: " + ", ".join(os.path.basename(l)[:-4] for l in lnks)
            self.status.setText("Installiert: " + names)
            QMessageBox.information(self, "Fertig", msg)
        self.start_job(work, f"Installiere {names} …", done)
        self.job.toolprog.connect(self.lib.card_progress)
        self.job.failed.connect(lambda m: self.lib.render())

    def remove_old(self, tool_id, folder):
        if self.busy():
            return
        plan = installer.old_version_plan(tool_id, folder)
        txt = (f"Ältere Version v{plan['version']} entfernen?\n\nOrdner: {folder}\n\n"
               f"Entfernt werden {len(plan['loeschen'])} unveränderte Datei(en) dieser Version.")
        if plan["cache_loeschen"]:
            txt += "\nDazu Zwischendaten: " + ", ".join(os.path.basename(c) for c in plan["cache_loeschen"])
        if plan["behalten"]:
            txt += f"\n\nBLEIBEN ERHALTEN ({len(plan['behalten'])}) – geändert oder deine Ergebnisse:\n  " + "\n  ".join(plan["behalten"][:10])
        txt += "\n\nDie aktuelle Version, VST3-Plugins und Verknüpfungen werden nicht angefasst."
        box = QMessageBox(QMessageBox.Warning, "Ältere Version entfernen", txt, QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        if box.exec() == QMessageBox.Yes:
            installer.remove_old_version(tool_id, plan)
            self.lib.render(); self.status.setText(f"v{plan['version']} entfernt.")

    def shortcut(self, t):
        lnk = installer.shortcut_path(t["name"])
        if os.path.exists(lnk) and QMessageBox.question(
                self, "Desktop-Verknüpfung", f"Auf dem Desktop gibt es schon:\n{os.path.basename(lnk)}\n\nErsetzen?") != QMessageBox.Yes:
            return
        icon = self._tool_ico(t)
        p = installer.create_shortcut(t["id"], t["name"], icon)
        self.status.setText("Verknüpfung erstellt: " + os.path.basename(p))
        QMessageBox.information(self, "Desktop-Verknüpfung", f"„{os.path.basename(p)[:-4]}“ liegt jetzt auf deinem Desktop.")

    def _tool_ico(self, t):
        """Tool-Icon als .ico für die Verknüpfung (aus dem Katalog-PNG), sonst das RE:F-Icon."""
        from PySide6.QtGui import QPixmap
        icons = os.path.join(core.DATA_DIR, "icons")
        png = next((os.path.join(icons, f) for f in os.listdir(icons) if f.startswith(t["id"] + "_") and f.endswith(".png")), None) \
            if os.path.isdir(icons) else None
        if png:
            ico = os.path.join(icons, t["id"] + ".ico")
            pm = QPixmap(png)
            if not pm.isNull() and pm.scaled(256, 256).save(ico, "ICO"):
                return ico
        return core.asset("icon.ico")

    def repair(self, t):
        if self.busy() or not t:
            return

        def done(r):
            txt = f"{len(r['repariert'])} Datei(en) wiederhergestellt."
            if r["gelassen"]:
                txt += "\n\nVon dir geänderte Dateien wurden NICHT angefasst:\n" + "\n".join(r["gelassen"][:15])
            QMessageBox.information(self, "Prüfen & Reparieren", txt); self.lib.render()
        self.start_job(lambda p, c, a: installer.repair(t, self.s, p, c), f"Prüfe {t['name']} …", done)

    def uninstall(self, tid):
        if self.busy():
            return
        plan = installer.uninstall_plan(tid, (self.tool(tid) or {}).get("cache_dirs", []))
        txt = (f"Ordner: {plan['ordner']}\n\nEntfernt werden {len(plan['loeschen'])} Datei(en), die der Hub installiert hat "
               f"und die unverändert sind.")
        if plan.get("verknuepfungen"):
            txt += "\nDesktop-Verknüpfung(en): " + ", ".join(os.path.basename(l) for l in plan["verknuepfungen"])
        if plan.get("cache_loeschen"):
            txt += "\nDazu vom Tool erzeugte Zwischendaten (Python-Umgebung, KI-Modelle):\n  " + "\n  ".join(plan["cache_loeschen"])
        if plan["vst3_loeschen"]:
            txt += "\nAußerdem aus dem VST3-Ordner:\n  " + "\n  ".join(plan["vst3_loeschen"])
        if plan["behalten"]:
            txt += f"\n\nBLEIBEN ERHALTEN ({len(plan['behalten'])}) – von dir geändert oder neu angelegt:\n  " + "\n  ".join(plan["behalten"][:12])
            if len(plan["behalten"]) > 12: txt += "\n  …"
        txt += "\n\nJetzt deinstallieren?"
        box = QMessageBox(QMessageBox.Warning, "Deinstallieren", txt, QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        installer.uninstall(tid, plan)
        self.lib.render(); self.status.setText("Deinstalliert.")

    # ---------- Diagnose ----------
    def run_diag(self):
        if self.busy():
            return
        self.start_job(lambda p, c, a: diagnose.run(self.s, self.catalog), "Prüfe System …",
                       lambda r: (self.diag.show_results(r), self.status.setText("Prüfung fertig.")), cancellable=False)

    def on_fix(self, a):
        kind = a[0]
        if kind == "pfad_setzen":
            self.s.set_path(a[1], a[2]); self.sett.load_values(); self.run_diag()
        elif kind == "pfad_waehlen":
            self.stack.setCurrentIndex(2); self.nav.button(2).setChecked(True); self.sett.browse(a[1])
        elif kind == "reparieren":
            self.repair(self.tool(a[1]) or {"id": a[1], "name": a[1], "version": core.load_installed()[a[1]]["version"],
                                             "type": "portable", "package": {}})
        elif kind == "neu_installieren" and self.tool(a[1]):
            self.install([self.tool(a[1])])

    def closeEvent(self, e):
        if self.job and self.job.isRunning():
            if QMessageBox.question(self, "Läuft noch", "Ein Auftrag läuft noch. Abbrechen und beenden?") != QMessageBox.Yes:
                e.ignore(); return
            self.job.cancel(); self.job.wait(5000)
        e.accept()


def main():
    if not core.log.handlers:
        core.setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName(core.APP_ID); app.setWindowIcon(app_icon()); app.setStyleSheet(stylesheet())
    os.makedirs(core.DATA_DIR, exist_ok=True)
    lock = QLockFile(os.path.join(core.DATA_DIR, "laeuft.lock")); lock.setStaleLockTime(30000)   # nach Absturz nach 30 s wieder frei
    if not lock.tryLock(100):
        QMessageBox.information(None, core.APP_NAME, "RE:F Hub läuft bereits."); return 0
    s = core.Settings()
    splash = Splash(s); splash.show(); app.processEvents()
    win = Main(s)
    core.load_patches(win)

    def show():
        splash.close(); win.show()
    QTimer.singleShot(2600, show)
    QTimer.singleShot(50, win.load_catalog)
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        core.log.critical(traceback.format_exc())
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(None, "RE:F Hub", "Unerwarteter Fehler – Details im Log:\n" + core.LOG_DIR)
        except Exception:
            pass
        sys.exit(1)
