"""Erzeugt Platzhalter-Icons im RE:F-Stil (256x256 PNG). Eigene PNGs mit gleichem Namen ersetzen sie einfach."""
import os, sys
from PIL import Image, ImageDraw, ImageFont
FONT = sys.argv[1] if len(sys.argv) > 1 else "C:/Windows/Fonts/segoeuib.ttf"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "catalog", "icons")
BG, BR, OR, MU = "#3a2e55", "#6a588f", "#fd9e4c", "#a99bc4"


def icon(name, txt, sub=None, S=256):
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([4, 4, S - 5, S - 5], radius=56, fill=BG, outline=BR, width=8)
    size = int(S * (0.42 if len(txt) <= 2 else 0.30 if len(txt) <= 3 else 0.235))
    f = ImageFont.truetype(FONT, size)
    x0, y0, x1, y1 = d.textbbox((0, 0), txt, font=f)
    w, h = x1 - x0, y1 - y0
    y = (S - h) // 2 - y0 - (20 if sub else 0)
    d.text(((S - w) // 2 - x0, y), txt, font=f, fill=OR)
    if sub:
        f2 = ImageFont.truetype(FONT, int(S * 0.105))
        bx = d.textbbox((0, 0), sub, font=f2)
        d.text(((S - (bx[2] - bx[0])) // 2 - bx[0], y + y0 + h + 22), sub, font=f2, fill=MU)
    for i in range(3):
        x = S - 74 + i * 18
        d.line([x, 32, x + 10, 50], fill=BR, width=5); d.ellipse([x - 6, 22, x + 6, 34], fill=BR)
    os.makedirs(OUT, exist_ok=True)
    im.save(os.path.join(OUT, name + ".png"))


if __name__ == "__main__":
    icon("stemsplitter", "STEM", "SPLITTER")
    icon("bpm-rechner", "BPM", "→ ms")
    icon("kickbasslink", "KBL", "KICK · BASS")
    icon("ref-mixmastering", "M&M", "MASTERING")
    icon("spectrum-emitter", "SE", "SPECTRUM")
    print("Icons erstellt in", os.path.normpath(OUT))
