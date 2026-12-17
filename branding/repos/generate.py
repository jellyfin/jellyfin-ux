#!/usr/bin/env python3
"""
Generates a Jellyfin repository header.

Usage:
    python generate.py root "Jellyfin"
    python generate.py main "Jellyfin for Android TV"
    python generate.py labs "Swiftfin"

root:   The Jellyfin server repo:   "The Free Software Media System"
main:   An official project:        "Part of the Jellyfin Project"
labs:   A Jellyfin Labs project:    "Part of Jellyfin Labs"

Writes to <name>.svg (lowercase, dashes) next to this script, or can be set using --out

The logo comes from branding/SVG/icon-transparent.svg, so headers follow it if it changes.

Requirements:
    pip install fonttools uharfbuzz
    Figtree and Inter installed on the machine that runs this (both free from Google Fonts).
    The text is turned into shapes, so the headers themselves need no fonts to display:
        https://fonts.google.com/specimen/Figtree
        https://fonts.google.com/specimen/Inter
"""

import argparse
import html
import os
import pathlib
import re
import sys

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = pathlib.Path(__file__).resolve().parent

TAGLINES = {
    "root": "The Free Software Media System",
    "main": "Part of the Jellyfin Project",
    "labs": "Part of Jellyfin Labs",
}

WIDTH, BAND, LOGO, INSET = 1080, 120, 150, 4
BODY = "#000B25"

LOGO_FILE = HERE.parent / "SVG" / "icon-transparent.svg"  # The official Jellyfin logo


def logo(x: float, y: float, size: float) -> str:
    """Place the official logo as-is, with its own colors, at x, y."""
    svg = LOGO_FILE.read_text()
    svg = re.sub(r"<\?xml.*?\?>|<!--.*?-->|<title>.*?</title>", "", svg, flags=re.S).strip()
    return re.sub(r"<svg\b[^>]*>", f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 512 512">',
                  svg, count=1)


FONT_DIRS = [
    pathlib.Path.home() / "Library" / "Fonts", pathlib.Path("/Library/Fonts"),  # macOS
    pathlib.Path("/usr/share/fonts"), pathlib.Path("/usr/local/share/fonts"),  # Linux
    pathlib.Path.home() / ".local" / "share" / "fonts", pathlib.Path.home() / ".fonts",
    pathlib.Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",  # Windows
    pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
]


def find_font(family: str, weight: int) -> pathlib.Path:
    """Find an installed, upright font in this family: the variable one if there is one,
    otherwise the static file closest to the weight."""
    best, best_gap = None, None
    for folder in FONT_DIRS:
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if path.suffix.lower() not in (".ttf", ".otf"):
                continue
            try:
                font = TTFont(path, lazy=True)
                names = font["name"]
                name = str(names.getDebugName(16) or names.getDebugName(1) or "")
                italic = font["head"].macStyle & 2 or font["OS/2"].fsSelection & 1
            except Exception:
                continue
            if name not in (family, f"{family} Variable") or italic:
                continue
            if "fvar" in font:
                return path
            gap = abs(font["OS/2"].usWeightClass - weight)
            if best_gap is None or gap < best_gap:
                best, best_gap = path, gap
    if best is None:
        sys.exit(f"{family} isn't installed. Get it from https://fonts.google.com/specimen/{family}")
    return best


class Font:
    """An installed font at one weight, used to turn text into shapes."""

    def __init__(self, family: str, axes: dict):
        face = hb.Face(hb.Blob.from_file_path(str(find_font(family, axes["wght"]))))
        self.font = hb.Font(face)
        have = {a.tag for a in face.axis_infos}
        self.font.set_variations({k: v for k, v in axes.items() if k in have})
        self.upm = face.upem

    def _shape(self, text: str):
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.font, buf, {"kern": True})
        return buf.glyph_infos, buf.glyph_positions

    def width(self, text: str, size: float) -> float:
        return sum(p.x_advance for p in self._shape(text)[1]) * size / self.upm

    def path(self, text: str, size: float, center_x: float, baseline: float, attrs: str) -> str:
        """The text as one <path>, centered on center_x."""
        scale = size / self.upm
        x = center_x - self.width(text, size) / 2
        pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
        infos, positions = self._shape(text)
        for info, pos in zip(infos, positions):
            gx, gy = x + pos.x_offset * scale, baseline - pos.y_offset * scale
            self.font.draw_glyph_with_pen(info.codepoint, TransformPen(pen, (scale, 0, 0, -scale, gx, gy)))
            x += pos.x_advance * scale
        return f'<path d="{pen.getCommands()}" {attrs}/>'


def build(kind: str, name: str) -> str:
    tagline = TAGLINES[kind]
    title = Font("Figtree", {"wght": 800})
    ui = Font("Inter", {"wght": 500, "opsz": 14})

    size = 34  # shrink long names to fit, but not below 22
    while title.width(name, size) > WIDTH - 96 and size > 22:
        size -= 1

    height = BAND + 35 + LOGO + 31
    box = f'x="{INSET}" y="{INSET}" width="{WIDTH - 2 * INSET}" height="{height - 2 * INSET}" rx="10"'
    name_path = title.path(name, size, WIDTH / 2, 60, 'fill="#FFFFFF"')
    tagline_path = ui.path(tagline, 20, WIDTH / 2, 94, 'fill="#FFFFFF" fill-opacity="0.85"')
    label = html.escape(f"{name}, {tagline.lower()}", quote=True)
    return (
        f'<svg viewBox="0 0 {WIDTH} {height}" width="100%" xmlns="http://www.w3.org/2000/svg" '
        f'role="img" aria-label="{label}"><title>{label}</title>'
        "<defs>"
        f"<clipPath id=\"jf-clip\"><rect {box}/></clipPath></defs>"
        '<g clip-path="url(#jf-clip)">'
        f'<rect width="{WIDTH}" height="{height}" fill="{BODY}"/>'
        f'<rect width="{WIDTH}" height="{BAND}" fill="#FFFFFF" fill-opacity="0.16"/>'
        f'<rect y="{BAND}" width="{WIDTH}" height="1" fill="#FFFFFF" fill-opacity="0.12"/>'
        f"{name_path}{tagline_path}"
        f"{logo((WIDTH - LOGO) / 2, BAND + 35, LOGO)}"
        "</g>"
        f'<rect {box} fill="none" stroke="#FFFFFF" stroke-opacity="0.16" stroke-width="1.5"/>'
        "</svg>\n"
    )


def main() -> None:
    p = argparse.ArgumentParser(description="Generate a Jellyfin repository header.")
    p.add_argument("kind", choices=TAGLINES, help="root (Jellyfin Server), main (Official Clients, SDKs, etc.), or labs")
    p.add_argument("name", help='Project name, e.g. "Jellyfin for Android TV", "Swiftfin", etc.')
    p.add_argument("--out", help="Output file (default: <name>.svg next to this script)")
    a = p.parse_args()

    slug = re.sub(r"[^a-z0-9]+", "-", a.name.lower()).strip("-")
    out = pathlib.Path(a.out) if a.out else HERE / f"{slug}.svg"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(a.kind, a.name))
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
