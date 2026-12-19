"""Seiten: Bibliothek, Diagnose, Einstellungen, Über, Spenden-Dialog."""
import os, json, threading, urllib.request
from PySide6.QtCore import Qt, Signal, QUrl, QTimer
from PySide6.QtGui import QPixmap, QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QWidget, QFrame, QLabel, QPushButton, QLineEdit, QHBoxLayout, QVBoxLayout,
                               QGridLayout, QScrollArea, QMenu, QMessageBox, QDialog, QDoubleSpinBox,
                               QFileDialog, QCheckBox, QButtonGroup, QPlainTextEdit, QSizePolicy)
import core, catalog, installer, diagnose
from ui_common import T, tinted, letter_icon, ProgressButton
from core import log

FILTERS = [("alle", "Alle"), ("fl", "FL Studio"), ("ableton", "Ableton"), ("windows", "Windows"), ("vst", "VST")]
DAW_LABEL = {"fl": "FL Studio", "ableton": "Ableton", "windows": "Windows"}
STATUS_TXT = {"neu": "", "installiert": "Installiert", "update": "Update verfügbar", "bald": "Bald verfügbar"}


def open_path(p):
    if p and os.path.exists(p):
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))


def open_url(u):
    if u:
        QDesktopServices.openUrl(QUrl(u))


# ======================= Bibliothek =======================
class ToolCard(QFrame):
    action = Signal(str, str)          # (aktion, tool_id)
    icon_ready = Signal(bytes)

    def __init__(self, tool, status, inst):
        super().__init__()
        self.setObjectName("card")
        self.tool = tool
        self.setMinimumWidth(280)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lay = QVBoxLayout(self); lay.setContentsMargins(16, 14, 16, 14); lay.setSpacing(8)
        top = QHBoxLayout(); lay.addLayout(top)
        self.icon = QLabel(); self.icon.setFixedSize(56, 56)
        initials = "".join(w[0] for w in tool["name"].replace("-", " ").split()[:3]).upper() or "?"
        self.icon.setPixmap(letter_icon(initials, 56))
        top.addWidget(self.icon)
        col = QVBoxLayout(); top.addLayout(col, 1)
        name = QLabel(tool["name"]); name.setStyleSheet("font-size: 12pt; font-weight: 700;")
        col.addWidget(name)
        ver = f"Neueste: v{tool['version']}" if status == "update" else f"v{tool['version']}"
        v = QLabel(ver); v.setObjectName("muted"); col.addWidget(v)
        ext = " (eigener Ordner)" if inst and inst.get("extern") else ""
        badge_txt = {"installiert": f"✔ Installiert: v{inst['version']}{ext}" if inst else "",
                     "update": f"Update: v{inst['version']}{ext} → v{tool['version']}" if inst else "",
                     "bald": "Bald verfügbar"}.get(status, "")
        if badge_txt:
            b = QLabel(badge_txt)
            col_ = {"installiert": T["ok"], "update": T["akzent"], "bald": T["text_schwach"]}[status]
            b.setStyleSheet(f"color:{col_}; font-weight:600;")
            col.addWidget(b)
        summ = QLabel(tool.get("summary", "")); summ.setWordWrap(True); summ.setObjectName("muted")
        lay.addWidget(summ)
        tags = [DAW_LABEL.get(d, d) for d in tool.get("daw", [])] + ([tool["category"]] if tool.get("category") else [])
        if tags:
            tl = QLabel("  ·  ".join(tags)); tl.setStyleSheet(f"color:{T['rahmen']}; font-size:9pt;")
            lay.addWidget(tl)
        row = QHBoxLayout(); lay.addLayout(row)
        start_btn = ("Starten", "start") if tool.get("start") else ("Ordner öffnen", "folder")
        main_btn = {"neu": ("Installieren", "install"),
                    # eigener Ordner: Starten bleibt Hauptknopf, Update nur übers ⋯-Menü
                    "update": start_btn if inst and inst.get("extern") else ("Aktualisieren", "install"),
                    "installiert": ("Starten" if tool.get("start") else "Ordner öffnen", "start" if tool.get("start") else "folder"),
                    "bald": ("Bald verfügbar", "")}[status]
        self.btn = ProgressButton(main_btn[0]); self.btn.setObjectName("primary" if main_btn[1] else "")
        self.btn.setEnabled(bool(main_btn[1]))
        self.btn.clicked.connect(lambda: self.action.emit(main_btn[1], tool["id"]))
        row.addWidget(self.btn, 1)
        more = QPushButton("⋯"); more.setFixedWidth(40); row.addWidget(more)
        m = QMenu(self)
        if not inst and tool.get("start") and status != "bald":
            m.addAction("Vorhandene Installation verwenden …", lambda: self.action.emit("adopt", tool["id"]))
        if inst and status == "update":
            m.addAction(f"Aktualisieren auf v{tool['version']} …", lambda: self.action.emit("install", tool["id"]))
            m.addAction(f"Update v{tool['version']} überspringen", lambda: self.action.emit("skip_update", tool["id"]))
            m.addSeparator()
        if inst and inst.get("extern"):
            m.addAction("Starten", lambda: self.action.emit("start", tool["id"]))
            m.addAction("Desktop-Verknüpfung erstellen", lambda: self.action.emit("shortcut", tool["id"]))
            m.addAction("Ordner öffnen", lambda: self.action.emit("folder", tool["id"]))
            m.addSeparator()
            m.addAction("Aus Hub austragen (Dateien bleiben)", lambda: self.action.emit("unregister", tool["id"]))
        elif inst:
            can_start = bool(inst.get("start") or tool.get("start"))
            m.addAction("Starten", lambda: self.action.emit("start", tool["id"])).setEnabled(can_start)
            m.addAction("Desktop-Verknüpfung erstellen", lambda: self.action.emit("shortcut", tool["id"])).setEnabled(can_start)
            m.addAction("Ordner öffnen", lambda: self.action.emit("folder", tool["id"]))
            m.addAction("Prüfen && Reparieren", lambda: self.action.emit("repair", tool["id"]))
            olds = [a for a in inst.get("alte_versionen", []) if os.path.isdir(a.get("ordner", ""))]
            if olds:
                sub = m.addMenu(f"Ältere Versionen ({len(olds)})")
                for a in sorted(olds, key=lambda a: core.vtuple(a["version"]), reverse=True):
                    sub.addAction(f"v{a['version']} – Ordner öffnen", lambda f=a["ordner"]: open_path(f))
                    sub.addAction(f"v{a['version']} – entfernen …", lambda f=a["ordner"]: self.action.emit("remove_old", tool["id"] + "|" + f))
                    sub.addSeparator()
            m.addSeparator()
            m.addAction("Deinstallieren …", lambda: self.action.emit("uninstall", tool["id"]))
        if tool.get("changelog"):
            m.addAction("Was ist neu?", lambda: self.action.emit("changelog", tool["id"]))
        if tool.get("homepage"):
            m.addAction("Webseite / Anleitung", lambda: open_url(tool["homepage"]))
        if m.isEmpty():
            m.addAction("Keine weiteren Aktionen").setEnabled(False)
        more.setMenu(m)
        self.icon_ready.connect(self._set_icon)
        if tool.get("icon"):
            threading.Thread(target=self._fetch_icon, daemon=True).start()

    def show_progress(self, p, text):
        t = text.lower()
        phase = ("Herunterladen" if p < 70 or t.startswith("lade") else
                 "Installieren" if p < 100 else "Fertig")
        self.btn.set_progress(p, phase)

    def _fetch_icon(self):
        try:
            src = catalog.resolve(self.tool.get("_base", ""), self.tool["icon"])
            cache = os.path.join(core.DATA_DIR, "icons", f"{self.tool['id']}_{os.path.basename(src)}")
            if os.path.isfile(cache):
                data = open(cache, "rb").read()
            else:
                data = catalog.fetch_bytes(src, timeout=10)
                os.makedirs(os.path.dirname(cache), exist_ok=True)
                with open(cache, "wb") as f:
                    f.write(data)
            self.icon_ready.emit(data)
        except Exception as e:
            log.info("Icon %s nicht geladen: %s", self.tool["id"], e)

    def _set_icon(self, data):
        pm = QPixmap(); pm.loadFromData(data)
        if not pm.isNull():
            self.icon.setPixmap(pm.scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))


class LibraryPage(QWidget):
    action = Signal(str, str)
    reload = Signal()

    def __init__(self, settings):
        super().__init__()
        self.s = settings
        self.data, self.cards = None, []
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 12)
        head = QHBoxLayout(); lay.addLayout(head)
        h = QLabel("Bibliothek"); h.setObjectName("h1"); head.addWidget(h)
        head.addStretch(1)
        self.src = QLabel(""); self.src.setObjectName("muted"); head.addWidget(self.src)
        rb = QPushButton("↻ Aktualisieren"); rb.clicked.connect(self.reload.emit); head.addWidget(rb)
        self.upd_all = QPushButton("Alle Updates installieren"); self.upd_all.setObjectName("primary")
        self.upd_all.clicked.connect(lambda: self.action.emit("update_all", "")); self.upd_all.hide()
        head.addWidget(self.upd_all)

        self.banner = QFrame(); self.banner.setObjectName("banner"); self.banner.hide()
        bl = QHBoxLayout(self.banner); self.banner_txt = QLabel(); bl.addWidget(self.banner_txt, 1)
        self.banner_btn = QPushButton("Herunterladen"); bl.addWidget(self.banner_btn)
        lay.addWidget(self.banner)

        bar = QHBoxLayout(); lay.addLayout(bar)
        self.search = QLineEdit(); self.search.setPlaceholderText("Suchen …  (Name, Beschreibung, Stichwort)")
        self.search.textChanged.connect(self.render); bar.addWidget(self.search, 1)
        self.grp = QButtonGroup(self); self.grp.setExclusive(True)
        for key, label in FILTERS:
            b = QPushButton(label); b.setObjectName("chip"); b.setCheckable(True)
            b.setChecked(key == self.s.data.get("filter", "alle"))
            b.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            self.grp.addButton(b); bar.addWidget(b)

        self.area = QScrollArea(); self.area.setWidgetResizable(True)
        self.inner = QWidget(); self.grid = QGridLayout(self.inner); self.grid.setSpacing(14)
        self.grid.setAlignment(Qt.AlignTop)
        self.area.setWidget(self.inner); lay.addWidget(self.area, 1)
        self.empty = QLabel(""); self.empty.setObjectName("muted"); self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        lay.addWidget(self.empty)
        er = QHBoxLayout(); er.addStretch(1); lay.addLayout(er)
        self.local_btn = QPushButton("Testmodus: Tool-Liste vom PC benutzen"); self.local_btn.setObjectName("primary")
        self.local_btn.clicked.connect(lambda: self.action.emit("catalog_local", "")); self.local_btn.hide(); er.addWidget(self.local_btn)
        self.online_btn = QPushButton("Zurück zur Online-Liste"); self.online_btn.clicked.connect(lambda: self.action.emit("catalog_online", ""))
        self.online_btn.hide(); er.addWidget(self.online_btn); er.addStretch(1)

    def card_progress(self, tid, p, text):
        for c in self.cards:
            if c.tool["id"] == tid:
                c.show_progress(p, text)

    def _set_filter(self, k):
        self.s["filter"] = k
        self.render()

    def set_catalog(self, data, source):
        self.data = data
        local = not str(data.get("_base", "")).startswith(("http://", "https://"))
        self.src.setText("TESTMODUS – Liste vom PC" if local else
                         "offline (zuletzt geladen " + data.get("_geladen", "?") + ")" if source == "zwischenspeicher" else "")
        self.src.setStyleSheet(f"color:{T['akzent']}; font-weight:700;" if local else "")
        self.local_btn.hide(); self.online_btn.setVisible(local)
        hub = data.get("hub") or {}
        if hub.get("version") and core.newer(hub["version"], core.VERSION):
            self.banner_txt.setText(f"Neue Version von RE:F Hub verfügbar: v{hub['version']}  (du hast v{core.VERSION})")
            try:
                self.banner_btn.clicked.disconnect()
            except Exception:
                pass
            self.banner_btn.clicked.connect(lambda: open_url(catalog.resolve(data.get("_base", ""), hub.get("download", ""))))
            self.banner.show()
        else:
            self.banner.hide()
        self.render()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self._relayout)

    def _cols(self):
        return max(1, (self.area.viewport().width() - 10) // 330)

    def _relayout(self):
        if not self.cards or getattr(self, "_last_cols", 0) == self._cols():
            return
        self._place()

    def _place(self):
        c = self._cols(); self._last_cols = c
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // c, i % c)

    def render(self):
        for card in self.cards:
            card.setParent(None); card.deleteLater()
        self.cards = []
        if not self.data:
            self.empty.setText("Katalog wird geladen …"); return
        inst = core.load_installed()
        flt, txt = self.s.data.get("filter", "alle"), self.search.text().strip()
        updates = 0
        order = {"update": 0, "installiert": 1, "neu": 2, "bald": 3}
        tools = sorted(self.data["tools"], key=lambda t: (order[catalog.tool_status(t, inst)], t["name"].lower()))
        for t in tools:
            st = catalog.tool_status(t, inst)
            updates += st == "update"
            if not catalog.matches(t, flt, txt):
                continue
            card = ToolCard(t, st, inst.get(t["id"]))
            card.action.connect(self.action.emit)
            self.cards.append(card)
        self._place()
        self.upd_all.setVisible(updates > 1)
        self.empty.setText("" if self.cards else "Keine Tools für diese Auswahl.")


# ======================= Diagnose =======================
class DiagnosePage(QWidget):
    fix = Signal(object)

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 12)
        head = QHBoxLayout(); lay.addLayout(head)
        h = QLabel("Fehlersuche"); h.setObjectName("h1"); head.addWidget(h); head.addStretch(1)
        self.copy = QPushButton("Bericht kopieren"); head.addWidget(self.copy)
        self.run_btn = QPushButton("▶ Prüfung starten"); self.run_btn.setObjectName("primary"); head.addWidget(self.run_btn)
        info = QLabel("Prüft Pfade, Speicherplatz, Programme (FL Studio, Ableton, Python) und ob alle installierten Tools vollständig "
                      "und unverändert sind. Reparieren holt nur fehlende Dateien zurück – deine Änderungen bleiben.")
        info.setWordWrap(True); info.setObjectName("muted"); lay.addWidget(info)
        self.area = QScrollArea(); self.area.setWidgetResizable(True)
        self.inner = QWidget(); self.list = QVBoxLayout(self.inner); self.list.setAlignment(Qt.AlignTop)
        self.area.setWidget(self.inner); lay.addWidget(self.area, 1)
        self.results = []
        self.copy.clicked.connect(lambda: QGuiApplication.clipboard().setText(diagnose.report_text(self.results)))

    def show_results(self, res):
        self.results = res
        while self.list.count():
            w = self.list.takeAt(0).widget()
            if w: w.deleteLater()
        col = {"ok": T["ok"], "warnung": T["warnung"], "fehler": T["fehler"]}
        sym = {"ok": "✔", "warnung": "!", "fehler": "✖"}
        last = None
        for r in sorted(res, key=lambda r: ["System", "Pfade", "Programme", "Tools"].index(r["bereich"])
                        if r["bereich"] in ("System", "Pfade", "Programme", "Tools") else 9):
            if r["bereich"] != last:
                h = QLabel(r["bereich"]); h.setObjectName("h2"); self.list.addWidget(h); last = r["bereich"]
            row = QFrame(); row.setObjectName("card"); rl = QHBoxLayout(row); rl.setContentsMargins(12, 8, 12, 8)
            s = QLabel(sym[r["status"]]); s.setFixedWidth(22); s.setStyleSheet(f"color:{col[r['status']]}; font-size:13pt; font-weight:700;")
            rl.addWidget(s)
            t = QLabel(f"<b>{r['name']}</b><br><span style='color:{T['text_schwach']}'>{_esc(r['text'])}</span>")
            t.setWordWrap(True); t.setTextInteractionFlags(Qt.TextSelectableByMouse); rl.addWidget(t, 1)
            a = r.get("aktion")
            if a:
                label = {"pfad_setzen": "Übernehmen", "pfad_waehlen": "Auswählen …", "reparieren": "Reparieren",
                         "neu_installieren": "Neu installieren"}[a[0]]
                b = QPushButton(label); b.clicked.connect(lambda _=False, a=a: self.fix.emit(a)); rl.addWidget(b)
            self.list.addWidget(row)


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ======================= Einstellungen =======================
class SettingsPage(QWidget):
    changed = Signal()

    def __init__(self, settings):
        super().__init__()
        self.s = settings
        outer = QVBoxLayout(self); outer.setContentsMargins(24, 20, 24, 12)
        h = QLabel("Einstellungen"); h.setObjectName("h1"); outer.addWidget(h)
        area = QScrollArea(); area.setWidgetResizable(True); inner = QWidget(); lay = QVBoxLayout(inner)
        area.setWidget(inner); outer.addWidget(area, 1)

        lay.addWidget(self._h2("Eigene Pfade"))
        n = QLabel("Jeder Ordner lässt sich frei wählen – z. B. Tools auf Laufwerk D:, eigener VST3-Ordner. "
                   "Bestehende Installationen bleiben, wo sie sind.")
        n.setWordWrap(True); n.setObjectName("muted"); lay.addWidget(n)
        g = QGridLayout(); lay.addLayout(g)
        self.edits = {}
        for r, (key, (label, default, _)) in enumerate(core.PATH_KEYS.items()):
            g.addWidget(QLabel(label), r, 0)
            e = QLineEdit(self.s.data["paths"].get(key, "")); e.setPlaceholderText(default or "nicht gesetzt")
            self.edits[key] = e; g.addWidget(e, r, 1)
            b = QPushButton("…"); b.setFixedWidth(40); b.setToolTip("Auswählen")
            b.clicked.connect(lambda _=False, k=key: self.browse(k)); g.addWidget(b, r, 2)
            if key in diagnose.FINDERS:
                a = QPushButton("Finden"); a.setToolTip("Automatisch suchen")
                a.clicked.connect(lambda _=False, k=key: self.autofind(k)); g.addWidget(a, r, 3)
        g.setColumnStretch(1, 1)

        lay.addWidget(self._h2("Katalog"))
        self.cat = QLineEdit(self.s["catalog_url"]); lay.addWidget(self.cat)
        c = QLabel("Adresse der Tool-Liste. Für eigene Sammlungen oder offline auch ein lokaler Dateipfad (…\\catalog.json).")
        c.setWordWrap(True); c.setObjectName("muted"); lay.addWidget(c)

        lay.addWidget(self._h2("Aussehen"))
        self.sound = QCheckBox("Startsound abspielen"); self.sound.setChecked(self.s["startsound"]); lay.addWidget(self.sound)
        mg = QGridLayout(); lay.addLayout(mg)
        self.media_lbl = {}
        rows = [("startsound", "Startsound", core.SOUND_EXTS, "Audio (*.wav *.flac *.mp3 *.ogg)"),
                ("startlogo", "Logo im Startbild", core.IMAGE_EXTS, "PNG mit Transparenz (*.png)"),
                ("logo_titel", "Logo in der Seitenleiste", core.IMAGE_EXTS, "PNG mit Transparenz (*.png)")]
        for r, (base, label, exts, flt) in enumerate(rows):
            mg.addWidget(QLabel(label), r, 0)
            l = QLabel(); l.setObjectName("muted"); self.media_lbl[base] = l; mg.addWidget(l, r, 1)
            b = QPushButton("Datei wählen …"); b.clicked.connect(lambda _=False, a=(base, label, exts, flt): self.pick_media(*a)); mg.addWidget(b, r, 2)
            if base == "startsound":
                t = QPushButton("▶ Anhören"); t.clicked.connect(self.play_sound); mg.addWidget(t, r, 3)
            z = QPushButton("Standard"); z.clicked.connect(lambda _=False, a=(base, label, exts): self.reset_media(*a)); mg.addWidget(z, r, 4)
        mg.setColumnStretch(1, 1)
        self._media_labels()
        ab = QHBoxLayout(); lay.addLayout(ab)
        b1 = QPushButton("Ordner mit eigenen Dateien öffnen"); b1.clicked.connect(self.open_assets); ab.addWidget(b1)
        h1 = QLabel("Änderungen an Logos gelten nach Neustart des Hubs. Farben: theme.json im gleichen Ordner.")
        h1.setObjectName("muted"); ab.addWidget(h1, 1)

        lay.addWidget(self._h2("Sichern & Übertragen"))
        bb = QHBoxLayout(); lay.addLayout(bb)
        for txt, fn in (("Exportieren …", self.export), ("Importieren …", self.import_),
                        ("Standardwerte", self.defaults), ("Logs öffnen", lambda: open_path(core.LOG_DIR))):
            b = QPushButton(txt); b.clicked.connect(fn); bb.addWidget(b)
        bb.addStretch(1)
        lay.addStretch(1)
        sv = QHBoxLayout(); outer.addLayout(sv); sv.addStretch(1)
        self.undo = QPushButton("Rückgängig"); self.undo.clicked.connect(self.load_values); sv.addWidget(self.undo)
        save = QPushButton("Speichern"); save.setObjectName("primary"); save.clicked.connect(self.save); sv.addWidget(save)

    def _h2(self, t):
        l = QLabel(t); l.setObjectName("h2"); l.setContentsMargins(0, 14, 0, 4); return l

    def load_values(self):
        for k, e in self.edits.items():
            e.setText(self.s.data["paths"].get(k, ""))
        self.cat.setText(self.s["catalog_url"]); self.sound.setChecked(self.s["startsound"])

    def browse(self, key):
        cur = self.edits[key].text() or core.PATH_KEYS[key][1]
        if key.endswith("_exe") or key == "python310":
            p, _ = QFileDialog.getOpenFileName(self, core.PATH_KEYS[key][0], os.path.dirname(cur), "Programme (*.exe)")
        else:
            p = QFileDialog.getExistingDirectory(self, core.PATH_KEYS[key][0], cur)
        if p:
            self.edits[key].setText(os.path.normpath(p))

    def autofind(self, key):
        p = diagnose.FINDERS[key]()
        if p:
            self.edits[key].setText(p)
        else:
            QMessageBox.information(self, "Nicht gefunden", f"{core.PATH_KEYS[key][0]} wurde nicht automatisch gefunden.\nBitte über „…“ auswählen.")

    def save(self):
        old_tools = self.s.path("tools_dir")
        for k, e in self.edits.items():
            self.s.data["paths"][k] = e.text().strip()
        self.s.data["catalog_url"] = self.cat.text().strip() or core.DEFAULT_CATALOG
        self.s.data["startsound"] = self.sound.isChecked()
        self.s.save()
        msg = "Gespeichert."
        if old_tools != self.s.path("tools_dir") and core.load_installed():
            msg += "\n\nNeue Tools landen im neuen Ordner. Bereits installierte bleiben am alten Ort und funktionieren weiter."
        QMessageBox.information(self, "Einstellungen", msg)
        self.changed.emit()

    def defaults(self):
        if QMessageBox.question(self, "Standardwerte", "Alle Pfade auf Standard zurücksetzen? (erst mit Speichern wirksam)") == QMessageBox.Yes:
            for k, e in self.edits.items():
                e.setText(core.PATH_KEYS[k][1])
            self.cat.setText(core.DEFAULT_CATALOG)

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "Einstellungen exportieren", "RE-F_Hub_Einstellungen.json", "JSON (*.json)")
        if p:
            self.s.export(p)

    def import_(self):
        p, _ = QFileDialog.getOpenFileName(self, "Einstellungen importieren", "", "JSON (*.json)")
        if p:
            try:
                self.s.import_(p); self.load_values(); self.changed.emit()
            except Exception as e:
                QMessageBox.warning(self, "Import", str(e))

    def _media_labels(self):
        for base, l in self.media_lbl.items():
            exts = core.SOUND_EXTS if base == "startsound" else core.IMAGE_EXTS
            own = core.user_asset(base, exts)
            l.setText("Eigene Datei: " + os.path.basename(own) if own else "Standard (RE:F)")

    def pick_media(self, base, label, exts, flt):
        p, _ = QFileDialog.getOpenFileName(self, label + " wählen", os.path.expanduser("~"), flt)
        if not p:
            return
        try:
            core.set_user_asset(base, p, exts)
            self._media_labels()
            if base == "startsound":
                self.play_sound()
            QMessageBox.information(self, label, f"Übernommen. Deine Original-Datei bleibt, wo sie ist.\n"
                                    f"{'Ist beim nächsten Start zu hören.' if base == 'startsound' else 'Wirkt nach Neustart des Hubs.'}")
        except Exception as e:
            QMessageBox.warning(self, label, str(e))

    def reset_media(self, base, label, exts):
        if not core.user_asset(base, exts):
            return
        if QMessageBox.question(self, label, "Wieder die RE:F-Standarddatei benutzen?\n(Deine Datei wird nur beiseitegelegt, nicht gelöscht.)") == QMessageBox.Yes:
            core.reset_user_asset(base, exts); self._media_labels()

    def play_sound(self):
        p = core.asset_any("startsound", core.SOUND_EXTS)
        if not p:
            return
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            self._pl, self._ao = QMediaPlayer(), QAudioOutput()
            self._pl.setAudioOutput(self._ao); self._ao.setVolume(0.7)
            self._pl.setSource(QUrl.fromLocalFile(p)); self._pl.play()
        except Exception as e:
            QMessageBox.warning(self, "Startsound", f"Abspielen nicht möglich: {e}")

    def open_assets(self):
        d = os.path.join(core.DATA_DIR, "assets")
        os.makedirs(d, exist_ok=True)
        readme = os.path.join(d, "LIESMICH.txt")
        if not os.path.exists(readme):
            src = core.asset("LIESMICH_Logos.txt")
            txt = open(src, encoding="utf-8").read() if src else ""
            with open(readme, "w", encoding="utf-8") as f:
                f.write("Dateien hier haben Vorrang vor den mitgelieferten (Ordner 'assets' neben der EXE).\r\n"
                        "Originale zum Kopieren: " + os.path.join(core.APP_DIR, "assets") + "\r\n\r\n" + txt)
        open_path(d)


# ======================= Über / Spenden =======================
class AboutPage(QWidget):
    donate = Signal()

    def __init__(self, links):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20); lay.setAlignment(Qt.AlignTop)
        logo = QLabel(); logo.setPixmap(tinted(core.asset("logo_titel.png"), T["logo_tint"], 120)); lay.addWidget(logo)
        h = QLabel(f"{core.APP_NAME}  v{core.VERSION}"); h.setObjectName("h1"); lay.addWidget(h)
        t = QLabel("Die Zentrale für alle RE:F-Tools: Plugins und Programme für FL Studio, Windows und bald Ableton Live – "
                   "kostenlos. Installiert, aktualisiert und repariert alles an einem Ort.")
        t.setWordWrap(True); lay.addWidget(t)
        self.patches = QLabel(); self.patches.setObjectName("muted"); lay.addWidget(self.patches)
        row = QHBoxLayout(); lay.addLayout(row)
        d = QPushButton("♥ Unterstützen"); d.setObjectName("primary"); d.clicked.connect(self.donate.emit); row.addWidget(d)
        self.link_btns = []
        for label, url in links:
            b = QPushButton(label); b.clicked.connect(lambda _=False, u=url: open_url(u)); row.addWidget(b)
        row.addStretch(1)
        lay.addSpacing(16)
        lic = QLabel("Nutzung kostenlos. Keine Weitergabe gegen Geld. Alle Tools ohne Gewähr – vor dem Installieren "
                     "wichtige Projekte sichern. Logs: " + core.LOG_DIR)
        lic.setWordWrap(True); lic.setObjectName("muted"); lic.setTextInteractionFlags(Qt.TextSelectableByMouse); lay.addWidget(lic)

    def showEvent(self, e):
        self.patches.setText("Geladene Patches: " + (", ".join(core.LOADED_PATCHES) or "keine"))
        super().showEvent(e)


class DonateDialog(QDialog):
    """Freiwillige Spende – 0 € ist ausdrücklich erlaubt."""

    def __init__(self, parent, kofi_url, context=""):
        super().__init__(parent)
        self.setWindowTitle("RE:F unterstützen")
        self.kofi = kofi_url
        lay = QVBoxLayout(self); lay.setContentsMargins(24, 20, 24, 20)
        logo = QLabel(); logo.setPixmap(tinted(core.asset("logo_titel.png"), T["logo_tint"], 80)); logo.setAlignment(Qt.AlignCenter)
        lay.addWidget(logo)
        t = QLabel((context + "\n\n" if context else "") +
                   "Alle RE:F-Tools sind kostenlos. Wenn sie dir helfen, freue ich mich über eine Spende.\n"
                   "Du entscheidest den Betrag – 0 € ist völlig okay.")
        t.setWordWrap(True); t.setAlignment(Qt.AlignCenter); lay.addWidget(t)
        row = QHBoxLayout(); lay.addLayout(row)
        self.amount = QDoubleSpinBox(); self.amount.setRange(0, 999); self.amount.setDecimals(0); self.amount.setSuffix(" €")
        self.amount.setValue(0); self.amount.setFixedWidth(110)
        for v in (0, 3, 5, 10, 20):
            b = QPushButton(f"{v} €"); b.clicked.connect(lambda _=False, v=v: self.amount.setValue(v)); row.addWidget(b)
        row.addWidget(self.amount)
        self.go = QPushButton(); self.go.setObjectName("primary"); lay.addWidget(self.go)
        self.amount.valueChanged.connect(self._upd); self._upd()
        self.go.clicked.connect(self._go)

    def _upd(self):
        v = int(self.amount.value())
        self.go.setText("Mit 0 € weiter – kostenlos" if v == 0 else f"{v} € über Ko-fi spenden")

    def _go(self):
        if int(self.amount.value()) > 0 and self.kofi:
            open_url(self.kofi)
        self.accept()
