"""Gemeinsames für die Oberfläche: Stil, Logos, Hintergrund-Aufträge."""
import threading, traceback
from PySide6.QtCore import Qt, QObject, QThread, Signal, QSize
from PySide6.QtGui import QPixmap, QPainter, QColor, QIcon, QFont, QImage, QPainterPath
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QPushButton
import core
from core import log

T = core.theme()


def stylesheet():
    t = T
    return f"""
    * {{ font-family: 'Segoe UI', sans-serif; font-size: 10pt; color: {t['text']}; }}
    QMainWindow, QWidget#root, QDialog {{ background: {t['hintergrund']}; }}
    QWidget#side {{ background: {t['flaeche']}; border-right: 1px solid {t['rahmen']}; }}
    QLabel#h1 {{ font-size: 18pt; font-weight: 700; color: {t['text']}; }}
    QLabel#h2 {{ font-size: 12pt; font-weight: 600; color: {t['akzent']}; }}
    QLabel#muted {{ color: {t['text_schwach']}; }}
    QFrame#card {{ background: {t['karte']}; border: 1px solid {t['rahmen']}; border-radius: 12px; }}
    QFrame#card:hover {{ border: 1px solid {t['akzent']}; }}
    QFrame#banner {{ background: {t['akzent']}; border-radius: 8px; }}
    QFrame#banner QLabel {{ color: #1a0f00; font-weight: 600; }}
    QPushButton {{ background: {t['flaeche']}; border: 1px solid {t['rahmen']}; border-radius: 8px; padding: 7px 14px; }}
    QPushButton:hover {{ border-color: {t['akzent']}; }}
    QPushButton:disabled {{ color: {t['text_schwach']}; border-color: {t['flaeche']}; }}
    QPushButton#primary {{ background: {t['akzent']}; color: #1a0f00; border: none; font-weight: 700; }}
    QPushButton#primary:hover {{ background: {t['akzent_hell']}; }}
    QPushButton#nav {{ background: transparent; border: none; text-align: left; padding: 10px 16px; font-size: 11pt; border-radius: 8px; }}
    QPushButton#nav:hover {{ background: {t['karte']}; }}
    QPushButton#nav:checked {{ background: {t['karte']}; color: {t['akzent']}; font-weight: 700; }}
    QPushButton#chip {{ border-radius: 14px; padding: 5px 12px; }}
    QPushButton#chip:checked {{ background: {t['akzent']}; color: #1a0f00; border: none; font-weight: 600; }}
    QLineEdit, QDoubleSpinBox, QPlainTextEdit {{ background: {t['flaeche']}; border: 1px solid {t['rahmen']}; border-radius: 6px; padding: 6px; selection-background-color: {t['akzent']}; }}
    QLineEdit:focus, QDoubleSpinBox:focus {{ border-color: {t['akzent']}; }}
    QProgressBar {{ background: {t['flaeche']}; border: 1px solid {t['rahmen']}; border-radius: 6px; height: 14px; text-align: center; }}
    QProgressBar::chunk {{ background: {t['akzent']}; border-radius: 5px; }}
    QScrollArea {{ border: none; background: transparent; }}
    QScrollBar:vertical {{ background: {t['hintergrund']}; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {t['rahmen']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QMenu {{ background: {t['flaeche']}; border: 1px solid {t['rahmen']}; }}
    QMenu::item:selected {{ background: {t['karte']}; color: {t['akzent']}; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; }}
    QToolTip {{ background: {t['flaeche']}; color: {t['text']}; border: 1px solid {t['rahmen']}; }}
    """


def tinted(path, color, height=None):
    """Lädt PNG, färbt (falls color) alle sichtbaren Pixel ein, skaliert auf Höhe."""
    pm = QPixmap(path) if path else QPixmap()
    if pm.isNull():
        return pm
    if height:
        pm = pm.scaledToHeight(height, Qt.SmoothTransformation)
    if color:
        img = QImage(pm.size(), QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.drawPixmap(0, 0, pm)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(img.rect(), QColor(color))
        p.end()
        pm = QPixmap.fromImage(img)
    return pm


def letter_icon(text, size=64):
    """Ersatz-Icon im RE:F-Stil, wenn ein Tool kein eigenes hat."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(T["karte"])); p.setPen(QColor(T["rahmen"]))
    p.drawRoundedRect(1, 1, size - 2, size - 2, size * 0.22, size * 0.22)
    f = QFont("Segoe UI", int(size * (0.34 if len(text) <= 2 else 0.24)), QFont.Bold)
    p.setFont(f); p.setPen(QColor(T["akzent"]))
    p.drawText(pm.rect(), Qt.AlignCenter, text)
    p.end()
    return pm


def app_icon():
    p = core.asset("icon.png") or core.asset("icon.ico")
    return QIcon(p) if p else QIcon(letter_icon("RE:F", 64))


class ProgressButton(QPushButton):
    """Knopf, der sich beim Installieren selbst zum Fortschrittsbalken macht:
    matter Hintergrund, füllt sich mit dem RE:F-Orange, Text mit Prozent in der Mitte."""

    def __init__(self, text=""):
        super().__init__(text)
        self._p = None            # None = normaler Knopf, -1 = unbestimmt, 0..100
        self._label = ""
        self.setMinimumHeight(36)

    def set_progress(self, p, label):
        self._p, self._label = p, label
        self.setEnabled(False)
        self.update()

    def clear_progress(self):
        self._p = None
        self.setEnabled(True)
        self.update()

    def paintEvent(self, e):
        if self._p is None:
            return super().paintEvent(e)
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath(); path.addRoundedRect(r, 8, 8)
        p.setClipPath(path)
        muted = QColor(T["akzent"]); muted.setAlpha(60)
        p.fillRect(r, muted)
        frac = 0.0 if self._p < 0 else max(0.0, min(1.0, self._p / 100))
        fill = QRectF(r.x(), r.y(), r.width() * frac, r.height())
        p.fillRect(fill, QColor(T["akzent"]))
        txt = self._label + ("" if self._p < 0 else f"  {self._p} %")
        f = self.font(); f.setBold(True); p.setFont(f)
        # heller Text auf mattem Teil, dunkler Text auf gefülltem Teil
        p.save(); p.setClipRect(QRectF(fill.right(), r.y(), r.width(), r.height()), Qt.IntersectClip)
        p.setPen(QColor(T["text"])); p.drawText(r, Qt.AlignCenter, txt); p.restore()
        p.save(); p.setClipRect(fill, Qt.IntersectClip)
        p.setPen(QColor("#1a0f00")); p.drawText(r, Qt.AlignCenter, txt); p.restore()
        p.setClipping(False)
        p.setPen(QColor(T["akzent"])); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, 8, 8)
        p.end()


class Job(QThread):
    """Führt fn(progress, cancel, ask) im Hintergrund aus."""
    progress = Signal(int, str)
    done = Signal(object)
    failed = Signal(str)
    asked = Signal(str, str)
    toolprog = Signal(str, int, str)      # (tool_id, prozent, text) für den Balken im Karten-Knopf

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn
        self._cancel = threading.Event()
        self._answer = None
        self._answered = threading.Event()

    def cancel(self):
        self._cancel.set()

    def ask(self, title, text):
        """Blockiert den Hintergrund-Thread, bis die Oberfläche geantwortet hat."""
        self._answered.clear()
        self.asked.emit(title, text)
        self._answered.wait()
        return self._answer

    def answer(self, value):
        self._answer = value
        self._answered.set()

    def run(self):
        try:
            res = self.fn(lambda p, t: self.progress.emit(-1 if p is None else int(p), t),
                          self._cancel.is_set, self.ask)
            self.done.emit(res)
        except Exception as e:
            import installer
            if isinstance(e, installer.Cancelled):
                self.failed.emit("Abgebrochen.")
            else:
                log.error("Auftrag fehlgeschlagen:\n%s", traceback.format_exc())
                self.failed.emit(str(e) or type(e).__name__)
