#!/usr/bin/env python3
"""
Generates a Jellyfin repository header as an SVG and a PNG.

Usage:
    python repo-header.py root "Jellyfin" --repo jellyfin
    python repo-header.py main "Jellyfin for Android TV" --repo jellyfin-androidtv
    python repo-header.py labs "Swiftfin" --repo Swiftfin

Options:
    --repo NAME         Repository name, used lowercased for the folder
    --format svg|png    Only write one format

Writes branding/repositories/<repo>/header.svg and header.png.

Requirements: pip install fonttools uharfbuzz resvg-py
"""

import argparse
import html
import logging
import os
import pathlib
import re
import sys
import urllib.request

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = pathlib.Path(__file__).resolve().parent
logging.getLogger("fontTools").setLevel(logging.ERROR)

TAGLINES = {
    "root": "The Free Software Media System",
    "main": "Part of the Jellyfin Project",
    "labs": "Part of Jellyfin Labs",
}

WIDTH, BAND, LOGO, INSET = 1080, 120, 150, 4
BODY = "#000B25"

LOGO_FILE = HERE.parent / "SVG" / "icon-transparent.svg"


def logo(x: float, y: float, size: float) -> str:
    svg = LOGO_FILE.read_text()
    svg = re.sub(r"<\?xml.*?\?>|<!--.*?-->|<title>.*?</title>", "", svg, flags=re.S).strip()
    return re.sub(r"<svg\b[^>]*>", f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 512 512">',
                  svg, count=1)


CACHE = pathlib.Path.home() / ".cache" / "jellyfin-branding"

FONT_DIRS = [
    CACHE,
    pathlib.Path.home() / "Library" / "Fonts", pathlib.Path("/Library/Fonts"),
    pathlib.Path("/System/Library/Fonts"),
    pathlib.Path("/usr/share/fonts"), pathlib.Path("/usr/local/share/fonts"),
    pathlib.Path.home() / ".local" / "share" / "fonts", pathlib.Path.home() / ".fonts",
    pathlib.Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
    pathlib.Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
]

DOWNLOADS = {
    "Figtree": "https://github.com/google/fonts/raw/main/ofl/figtree/Figtree%5Bwght%5D.ttf",
    "Inter": "https://github.com/google/fonts/raw/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf",
}

FALLBACKS = ["Arial", "Helvetica Neue", "Helvetica", "DejaVu Sans", "Liberation Sans", "Noto Sans", "Segoe UI"]


def search(family: str, weight: int):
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
    return best


def download(family: str) -> bool:
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        target = CACHE / f"{family}.ttf"
        with urllib.request.urlopen(DOWNLOADS[family], timeout=20) as r:
            data = r.read()
        target.write_bytes(data)
        TTFont(target)
        return True
    except Exception:
        return False


def find_font(family: str, weight: int) -> pathlib.Path:
    path = search(family, weight)
    if path:
        return path
    if download(family):
        print(f"Downloaded {family} to {CACHE}")
        path = search(family, weight)
        if path:
            return path
    for other in FALLBACKS:
        path = search(other, weight)
        if path:
            print(f"Warning: {family} not found, using {other}", file=sys.stderr)
            return path
    sys.exit(f"{family} not found")


class Font:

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

    size = 34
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


def png(svg: str, zoom: int = 3) -> bytes:
    import resvg_py

    svg = svg.replace('width="100%"', f'width="{WIDTH}"', 1)
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=zoom))


def main() -> None:
    p = argparse.ArgumentParser(description="Generate a Jellyfin repository header.")
    p.add_argument("kind", choices=TAGLINES)
    p.add_argument("name")
    p.add_argument("--format", choices=["both", "svg", "png"], default="both")
    p.add_argument("--repo")
    a = p.parse_args()

    folder = re.sub(r"[^a-z0-9.]+", "-", (a.repo or a.name).lower()).strip("-")
    out = HERE.parent / "repositories" / folder
    svg = build(a.kind, a.name)
    for ext in ("svg", "png"):
        if a.format not in ("both", ext):
            continue
        path = out / f"header.{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        if ext == "svg":
            path.write_text(svg)
        else:
            path.write_bytes(png(svg))
        print(f"Wrote {path.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
