# RE:F Hub – Stand

**Version:** v1.0.1 (2026-12-18, Pause um 16:00)

## Fertig
- Hub-Quellcode `hub/` (start, core, catalog, installer, diagnose, ui_common, ui_pages, main) – PySide6
- v1.0.1: Fehlerfänger beim Start (`hub/start.py`, RE-F_Hub_Fehler.txt), Sperre nach Absturz 30 s,
  Testmodus (Tool-Liste vom PC, installiert aus dist\releases), Startsound/Logos per Datei wählen
- Logos/Startsound aus der Spectrum Emitter Zentrale in `assets/`
- Katalog + Icons, Releases StemSplitter v1.0.1 und BPM-Rechner v1.0.0 in `dist/releases/`
- `build.bat`, `TEST_Hub_Start.bat`, `tools/make_release.py`, Download-Seite `docs/`, `VEROEFFENTLICHEN.txt`
- Wegweiser `Wegweiser/RE-F_Wegweiser.html` (17 Schritte, auch als Claude-Artifact)

## Getestet
- Cloud: Kern (Katalog, Download, Installieren, Prüfen, Reparieren, Deinstallieren, Testmodus, eigene Medien)
- PC: Build v1.0.0 lief durch; Start aus Quellcode (TEST_Hub_Start.bat) ohne Fehler, Fenster öffnete sich
- Re:Frag hat die EXE ausführen können

## Veröffentlicht (19.12.2026)
- GitHub: https://github.com/refragment2-lab/ref-hub (öffentlich)
- Download-Seite: https://refragment2-lab.github.io/ref-hub/ (mit LinkedIn-Vorschaubild docs/assets/og-preview.png)
- Hub-Release hub-v1.0.0 (RE-F_Hub_Windows.zip); Tool-Pakete liegen in pakete/ (kein Release nötig)
- Ko-fi: https://ko-fi.com/ref0ref1ref2ref3
- LinkedIn-Beitrag gepostet und unter „Featured“ angeheftet; ein Artikel-Entwurf liegt noch unveröffentlicht in LinkedIn
- Wegweiser Schritte 1–17 erledigt

## Wichtig für später
- Es gibt zwei Ordner: Desktop\ClaudeAI-Expiriments\REF-Hub-v1 (Arbeitsordner) und der GitHub-Desktop-Ordner (ref-hub).
  Vor jedem Hochladen in GitHub Desktop erst „Fetch origin“ + „Pull origin“. Besser: künftig nur im GitHub-Desktop-Ordner arbeiten.
- Neues Tool: tools\make_release.py → ZIP in pakete\, catalog.json angepasst → GitHub Desktop Commit + Push.

## Offen
1. ERLEDIGT: `BAUEN_UND_STARTEN_Hub.bat` (getestet OK)
2. BAUEN_UND_STARTEN_Hub.bat ausführen und testen: Testmodus-Knopf, Startsound wählen (getestet OK lt. Re:Frag 19.12.),
   NEU: Desktop-Verknüpfung im ⋯-Menü, Fortschrittsbalken im Installieren-Knopf
3. ERLEDIGT: Wegweiser 1–17
4. VST-Releases: KickBassLink, Mix&Mastering, Spectrum Emitter (ohne KeyGen/Lizenz-Admin)
5. Ableton-Tools; optional Code-Signatur gegen SmartScreen

## Starttext für neuen Chat
Weiter mit RE:F Hub. Lies C:\Users\fat3m\Desktop\ClaudeAI-Expiriments\REF-Hub-v1\WEITERMACHEN.md und fang mit Punkt 1 an.
