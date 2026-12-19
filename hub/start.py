"""Startpunkt der EXE: fängt JEDEN Fehler ab (auch beim Laden von Qt) und zeigt ihn an,
statt still zu verschwinden. Fehlertext landet zusätzlich in RE-F_Hub_Fehler.txt neben der EXE
und im Log (%APPDATA%\\RE-F Hub\\logs)."""
import os, sys, traceback, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _report(text):
    exe_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for d in (exe_dir, os.path.join(os.environ.get("APPDATA", exe_dir), "RE-F Hub")):
        try:
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "RE-F_Hub_Fehler.txt"), "a", encoding="utf-8") as f:
                f.write(f"===== {stamp} =====\n{text}\n")
        except Exception:
            pass
    try:
        print(text, file=sys.stderr)
    except Exception:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "RE:F Hub konnte nicht starten.\n\n" + text[-1500:] +
                                         "\n\nDetails: RE-F_Hub_Fehler.txt neben der EXE", "RE:F Hub – Fehler", 0x10)
    except Exception:
        pass


def run():
    try:
        import core
        core.setup_logging()
    except Exception:
        _report(traceback.format_exc()); return 1
    try:
        import main
        return main.main()
    except SystemExit as e:
        return e.code
    except BaseException:
        tb = traceback.format_exc()
        try:
            core.log.critical(tb)
        except Exception:
            pass
        _report(tb)
        return 1


if __name__ == "__main__":
    sys.exit(run() or 0)
