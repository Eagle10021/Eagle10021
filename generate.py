#!/usr/bin/env python3
"""Builds the Material 3 Expressive artwork and README.md for the GitHub profile.

Usage:  python3 generate.py
Needs:  fonttools, materialyoucolor (pip). The font and icons are downloaded
        into .cache/ on the first run.

Edit SEEDS to change the colours, or the content lists to change the text.
Text is converted to vector paths, so it looks the same on every device.
"""
import base64
import math
import re
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from materialyoucolor.hct import Hct
from materialyoucolor.palettes.tonal_palette import TonalPalette

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "assets"
CACHE = ROOT / ".cache"
USER = "Eagle10021"

# --------------------------------------------------------------------- colour
SEEDS = {
    "piggy": "#FDDDE6",      # Piggy Pink
    "promise": "#F5D1CF",    # Pinky Promise
    "phrolova": "#A3142C",   # spider lily crimson
    "keeper": "#3B5BD6",     # Shorekeeper blue
}


def hct(hex_colour):
    return Hct.from_int(0xFF000000 | int(hex_colour[1:], 16))


def palette(seed, chroma=None):
    c = hct(SEEDS[seed])
    return TonalPalette.from_hue_and_chroma(c.hue, c.chroma if chroma is None else chroma)


P = palette("piggy", 46)
S = palette("promise", 24)
L = palette("phrolova")
B = palette("keeper", 52)
N = palette("piggy", 7)


def tone(pal, t):
    return "#%06x" % (pal.tone(t) & 0xFFFFFF)


def scheme(dark):
    pick = lambda light_tone, dark_tone: dark_tone if dark else light_tone
    c = {
        "surface": tone(N, pick(97, 12)),
        "surfaceHigh": tone(N, pick(92, 20)),
        "onSurface": tone(N, pick(10, 92)),
        "onSurfaceVar": tone(N, pick(32, 80)),
        "outline": tone(N, pick(52, 60)),
    }
    for name, pal in (("primary", P), ("secondary", S), ("lily", L), ("blue", B)):
        key = name.capitalize()
        c[name] = tone(pal, pick(42, 82))
        c["on" + key] = tone(pal, pick(100, 20))
        c[name + "Box"] = tone(pal, pick(90, 28))
        c["on" + key + "Box"] = tone(pal, pick(12, 92))
    if not dark:
        # The two favourite pinks are used exactly as given.
        c["primaryBox"] = SEEDS["piggy"]
        c["secondaryBox"] = SEEDS["promise"]
    else:
        c["primary"] = tone(P, 85)
    return c


THEMES = {"light": scheme(False), "dark": scheme(True)}

# --------------------------------------------------------------------- assets
FONT_URL = ("https://raw.githubusercontent.com/google/fonts/main/ofl/googlesansflex/"
            "GoogleSansFlex%5BROND%2Copsz%2Cslnt%2Cwdth%2Cwght%5D.ttf")
ICON_URL = "https://cdn.jsdelivr.net/npm/simple-icons@13/icons/{}.svg"


def cached(name, url):
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r:
            path.write_bytes(r.read())
    return path


FONT = TTFont(cached("GoogleSansFlex.ttf", FONT_URL))
CMAP = FONT.getBestCmap()
UPM = FONT["head"].unitsPerEm


def icon_path(slug):
    svg = cached(slug + ".svg", ICON_URL.format(slug)).read_text()
    return re.search(r'<path d="([^"]+)"', svg).group(1)


def art(name):
    data = (ROOT / "art" / name).read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(data).decode()


# --------------------------------------------------------------------- canvas
class Svg:
    def __init__(self, w, h, label):
        self.w, self.h, self.label = w, h, label
        self.body, self.defs, self.glyphs = [], [], {}
        self._sets = {}
        self.n = 0

    def add(self, s):
        self.body.append(s)

    def uid(self):
        self.n += 1
        return f"u{self.n}"

    def _style(self, wght, rond, opsz):
        key = (wght, rond, opsz)
        if key not in self._sets:
            self._sets[key] = FONT.getGlyphSet(location={"wght": wght, "ROND": rond, "opsz": opsz})
        return self._sets[key]

    def measure(self, s, size, wght=400, rond=50, track=0):
        gs = self._style(wght, rond, max(6, min(144, size)))
        units = sum(gs[CMAP.get(ord(ch), ".notdef")].width for ch in s)
        return units * size / UPM + track * max(0, len(s) - 1)

    def text(self, x, y, s, size, fill, wght=400, rond=50, track=0, anchor="start"):
        opsz = max(6, min(144, size))
        gs = self._style(wght, rond, opsz)
        width = self.measure(s, size, wght, rond, track)
        x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
        k = size / UPM
        uses, pen_x = [], 0.0
        for ch in s:
            name = CMAP.get(ord(ch), ".notdef")
            key = (name, wght, rond, opsz)
            if key not in self.glyphs:
                pen = SVGPathPen(gs, ntos=lambda v: f"{v:.0f}")
                gs[name].draw(pen)
                gid = f"g{len(self.glyphs)}"
                self.glyphs[key] = gid if pen.getCommands() else None
                if pen.getCommands():
                    self.defs.append(f'<path id="{gid}" d="{pen.getCommands()}"/>')
            if self.glyphs[key]:
                uses.append(f'<use href="#{self.glyphs[key]}" x="{pen_x:.0f}"/>')
            pen_x += gs[name].width + track / k
        self.add(f'<g fill="{fill}" transform="translate({x:.2f} {y:.2f}) scale({k:.5f} {-k:.5f})">'
                 + "".join(uses) + "</g>")
        return width

    def wrap(self, s, size, width, wght=400, rond=50):
        lines, line = [], ""
        for word in s.split():
            trial = f"{line} {word}".strip()
            if line and self.measure(trial, size, wght, rond) > width:
                lines.append(line)
                line = word
            else:
                line = trial
        return lines + [line]

    def paragraph(self, x, y, s, size, fill, width, leading=1.4, **kw):
        lines = self.wrap(s, size, width, kw.get("wght", 400), kw.get("rond", 50))
        for i, line in enumerate(lines):
            self.text(x, y + i * size * leading, line, size, fill, **kw)
        return len(lines)

    def rect(self, x, y, w, h, r, fill, extra=""):
        """Rounded rectangle; r is one radius or (tl, tr, br, bl)."""
        tl, tr, br, bl = r if isinstance(r, tuple) else (r,) * 4
        self.add(f'<path fill="{fill}" {extra} d="M{x + tl},{y}H{x + w - tr}'
                 f'A{tr},{tr} 0 0 1 {x + w},{y + tr}V{y + h - br}'
                 f'A{br},{br} 0 0 1 {x + w - br},{y + h}H{x + bl}'
                 f'A{bl},{bl} 0 0 1 {x},{y + h - bl}V{y + tl}A{tl},{tl} 0 0 1 {x + tl},{y}Z"/>')

    def icon(self, slug, x, y, size, fill):
        self.add(f'<path fill="{fill}" transform="translate({x:.1f} {y:.1f}) scale({size / 24:.4f})" '
                 f'd="{icon_path(slug)}"/>')

    def save(self, name):
        OUT.mkdir(exist_ok=True)
        (OUT / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.label, {chr(34): "&quot;"})}">'
            f'<defs>{"".join(self.defs)}</defs>{"".join(self.body)}</svg>\n')


# --------------------------------------------------------------------- shapes
def polar(radius_fn, n=96):
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n - math.pi / 2
        r = radius_fn(a + math.pi / 2)
        pts.append(f"{r * math.cos(a):.1f},{r * math.sin(a):.1f}")
    return "M" + "L".join(pts) + "Z"


def cookie(R, lobes, depth):
    return polar(lambda a: R * (1 - depth + depth * math.cos(lobes * a)))


def squircle(R, power=4):
    return polar(lambda a: R * 0.9 / (abs(math.cos(a)) ** power + abs(math.sin(a)) ** power) ** (1 / power))


def spin(seconds, reverse=False):
    end = -360 if reverse else 360
    return (f'<animateTransform attributeName="transform" type="rotate" from="0" to="{end}" '
            f'dur="{seconds}s" repeatCount="indefinite"/>')


def shape(svg, cx, cy, d, fill, seconds=None, reverse=False, angle=0, extra=""):
    anim = spin(seconds, reverse) if seconds else ""
    svg.add(f'<g transform="translate({cx} {cy}) rotate({angle})"><path fill="{fill}" {extra} d="{d}">'
            f'{anim}</path></g>')


def morph(svg, cx, cy, R, fill, seconds=9):
    """Loading-indicator style shape that morphs between Material shapes while turning."""
    steps = [cookie(R, 12, .06), cookie(R, 4, .16), squircle(R), cookie(R, 7, .09), cookie(R, 2, .17)]
    steps.append(steps[0])
    keys = ";".join(f"{i / (len(steps) - 1):.3f}" for i in range(len(steps)))
    splines = ";".join([".3 0 .2 1"] * (len(steps) - 1))
    svg.add(f'<g transform="translate({cx} {cy})"><g><path fill="{fill}" d="{steps[0]}">'
            f'<animate attributeName="d" dur="{seconds}s" repeatCount="indefinite" calcMode="spline" '
            f'keyTimes="{keys}" keySplines="{splines}" values="{";".join(steps)}"/></path>'
            f'{spin(seconds * 1.6)}</g></g>')


def emblem(svg, cx, cy, R, image, d, ring, seconds, reverse=False):
    """Official art seen through a slowly turning shape, with a coloured rim."""
    clip = svg.uid()
    svg.defs.append(f'<clipPath id="{clip}"><path d="{d}">{spin(seconds, reverse)}</path></clipPath>')
    shape(svg, cx, cy, d, ring, seconds, reverse, extra=f'stroke="{ring}" stroke-width="12" stroke-linejoin="round"')
    k = (R - 2) / R
    if R <= 40:
        image = image.replace(".jpg", "-small.jpg")
    svg.add(f'<g transform="translate({cx} {cy}) scale({k:.4f})"><g clip-path="url(#{clip})">'
            f'<image href="{art(image)}" x="{-R}" y="{-R}" width="{2 * R}" height="{2 * R}"/></g></g>')


def wave(svg, x, y, width, colour, amp=4, length=32, thick=5):
    clip = svg.uid()
    svg.defs.append(f'<clipPath id="{clip}"><rect x="{x}" y="{y - amp - thick}" width="{width}" '
                    f'height="{2 * (amp + thick)}" rx="{thick / 2}"/></clipPath>')
    pts = []
    i = -length
    while i <= width + length:
        pts.append(f"{x + i:.1f},{y + amp * math.sin(2 * math.pi * i / length):.2f}")
        i += 2
    svg.add(f'<g clip-path="url(#{clip})"><path fill="none" stroke="{colour}" stroke-width="{thick}" '
            f'stroke-linecap="round" d="M{"L".join(pts)}">'
            f'<animateTransform attributeName="transform" type="translate" from="0 0" to="{length} 0" '
            f'dur="1.8s" repeatCount="indefinite"/></path></g>')


# --------------------------------------------------------------------- pieces
TAGLINE = "I like knowing how things work all the way down, and fixing them when they don't."
ROLES = [("Computer Engineering Technology", "secondary"), ("IT support", "lily"),
         ("Linux & self-hosting", "blue")]


def chip(svg, c, x, y, label, role, size=15, h=36):
    w = svg.measure(label, size, 600, 100) + 32
    svg.rect(x, y, w, h, h / 2, c[role])
    svg.text(x + 16, y + h / 2 + size * .36, label, size, c["on" + role.capitalize()], 600, 100)
    return w


def hero(theme, mobile):
    c = THEMES[theme]
    w, h = (440, 640) if mobile else (860, 400)
    svg = Svg(w, h, "Hi, I'm Arsh. Computer Engineering Technology student, IT support, "
                    "Linux and self-hosting. " + TAGLINE)
    frame = svg.uid()
    svg.defs.append(f'<clipPath id="{frame}"><rect width="{w}" height="{h}" rx="48"/></clipPath>')
    svg.add(f'<g clip-path="url(#{frame})">')
    svg.rect(0, 0, w, h, 0, c["primaryBox"])
    ink = c["onPrimaryBox"]

    if mobile:
        shape(svg, 400, 60, cookie(110, 8, .07), c["secondaryBox"], 60)
        svg.text(34, 76, "Hi, I'm", 44, ink, 500, 100)
        svg.text(28, 190, "Arsh", 128, c["primary"], 850, 100, -3)
        y = 218
        x = 34
        for label, role in ROLES:
            tw = svg.measure(label, 15, 600, 100) + 32
            if x + tw > w - 28:
                x, y = 34, y + 44
            x += chip(svg, c, x, y, label, role) + 8
        svg.paragraph(34, y + 74, TAGLINE, 19, ink, w - 72, wght=450)
        shape(svg, 220, 520, cookie(132, 12, .05), c["secondaryBox"], 50, True)
        emblem(svg, 140, 505, 90, "lily.jpg", cookie(90, 9, .065), c["lily"], 40)
        emblem(svg, 308, 540, 76, "butterfly.jpg", cookie(76, 4, .13), c["blue"], 32, True)
        morph(svg, 330, 430, 30, c["primary"])
        shape(svg, 72, 598, cookie(20, 4, .2), c["secondary"], 14)
    else:
        shape(svg, 690, 196, cookie(188, 12, .045), c["secondaryBox"], 70)
        svg.text(54, 86, "Hi, I'm", 46, ink, 500, 100)
        svg.text(46, 218, "Arsh", 152, c["primary"], 850, 100, -4)
        x = 54
        for label, role in ROLES:
            x += chip(svg, c, x, 252, label, role) + 8
        svg.paragraph(54, 326, TAGLINE, 19, ink, 450, wght=450)
        emblem(svg, 640, 150, 112, "lily.jpg", cookie(112, 9, .065), c["lily"], 44)
        emblem(svg, 750, 285, 86, "butterfly.jpg", cookie(86, 4, .13), c["blue"], 34, True)
        morph(svg, 788, 74, 34, c["primary"])
        shape(svg, 578, 318, cookie(27, 4, .2), c["secondary"], 14)
        shape(svg, 494, 76, squircle(17), c["lily"], 20, True, 20)
    svg.add("</g>")
    svg.save(f"hero{'-mobile' if mobile else ''}-{theme}.svg")


BUTTONS = {
    "portfolio": ("Portfolio", "googlechrome", "https://manifest.01blue.org", "primary"),
    "resume": ("Resume", None, "https://manifest.01blue.org/assets/Arshdeep-Sahota-Resume.pdf", "secondaryBox"),
    "email": ("Email me", "gmail", "mailto:eagle.sahota@gmail.com", "outline"),
}
DOC_ICON = ("M6 2h8l6 6v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm7 1.5V9h5.500z"
            "M8 13v2h8v-2zm0 4v2h6v-2z")


def button(theme, key):
    c = THEMES[theme]
    label, slug, _, kind = BUTTONS[key]
    probe = Svg(1, 1, "")
    w = round(probe.measure(label, 18, 650, 100) + 88)
    svg = Svg(w, 60, label)
    if kind == "outline":
        svg.rect(1.5, 3.5, w - 3, 53, 26.5, c["surface"], f'stroke="{c["primary"]}" stroke-width="2"')
        fg = c["primary"]
    else:
        fg = c["onPrimary"] if kind == "primary" else c["onSecondaryBox"]
        # The filled button is squarer than the others, as in expressive button groups.
        svg.rect(0, 2, w, 56, 18 if kind == "primary" else 28, c[kind])
    if slug:
        svg.icon(slug, 26, 20, 20, fg)
    else:
        svg.add(f'<path fill="{fg}" fill-rule="evenodd" transform="translate(25 19) scale(.92)" d="{DOC_ICON}"/>')
    svg.text(57, 37, label, 18, fg, 650, 100)
    svg.save(f"button-{key}-{theme}.svg")
    return w


SECTIONS = {"about": ("About me", "primary", (9, .08)), "projects": ("Projects", "lily", (4, .16)),
            "toolbox": ("Toolbox", "blue", (7, .1)), "stats": ("GitHub stats", "secondary", (12, .07))}


def header(theme, key):
    c = THEMES[theme]
    title, role, (lobes, depth) = SECTIONS[key]
    svg = Svg(420, 64, title)
    tw = svg.measure(title, 28, 750, 100)
    start = (420 - (tw + 56)) / 2
    svg.rect(start - 12, 4, tw + 80, 56, 28, c[role + "Box"])
    shape(svg, start + 18, 32, cookie(17, lobes, depth), c[role], 12)
    svg.text(start + 46, 42, title, 28, c["on" + role.capitalize() + "Box"], 750, 100)
    left = start - 12
    if left > 30:
        wave(svg, 4, 32, left - 18, c[role], thick=4, length=28)
        wave(svg, 420 - left + 14, 32, left - 18, c[role], thick=4, length=28)
    svg.save(f"header-{key}-{theme}.svg")


ABOUT = [
    ("college", "Algonquin College", "secondary", (48, 16, 48, 16), None,
     "Computer Engineering Technology: Computing Science in Ottawa. Dean's List, graduating 2027."),
    ("support", "IT support", "primary", (16, 48, 16, 48), None,
     "Help-desk co-op at Prysmian Group, plus years of freelance repairs, PC builds and data recovery."),
    ("server", "Phrolova, my server", "lily", (16, 48, 16, 48), "lily.jpg",
     "A home server with about 30 Docker services, Home Assistant and a voice assistant I trained myself."),
    ("desktop", "Daily driver", "blue", (48, 16, 48, 16), "butterfly.jpg",
     "Arch Linux + KDE on a Lenovo Legion, so most of my tools are built for Linux."),
]


def about_card(theme, item):
    c = THEMES[theme]
    key, title, role, radii, image, body = item
    svg = Svg(400, 190, f"{title}: {body}")
    ink = c["on" + role.capitalize() + "Box"]
    svg.rect(0, 0, 400, 190, radii, c[role + "Box"])
    on = c["on" + role.capitalize()]
    if image:
        emblem(svg, 56, 54, 32, image, cookie(32, 9 if role == "lily" else 4, .07 if role == "lily" else .12),
               c[role], 24)
    else:
        shape(svg, 56, 54, cookie(36, 12 if key == "college" else 7, .08), c[role], 30)
        if key == "college":   # mortarboard
            d = "M12 3 1 9l11 6 9-4.9V17h2V9zM5 13.2v4L12 21l7-3.8v-4L12 17z"
        else:                  # wrench
            d = ("M22.7 19l-9.1-9.1c.9-2.3.4-5-1.5-6.9-2-2-5-2.4-7.4-1.3L9 6 6 9 1.6 4.7C.4 7.1.9 10.1 "
                 "2.9 12.1c1.9 1.9 4.6 2.4 6.9 1.5l9.1 9.1c.4.4 1 .4 1.4 0l2.3-2.3c.5-.4.5-1.1.1-1.4z")
        svg.add(f'<path fill="{on}" transform="translate(40 38) scale(1.34)" d="{d}"/>')
    svg.text(108, 63, title, 24, ink, 750, 100)
    svg.paragraph(26, 123, body, 16.5, ink, 350, wght=450)
    svg.save(f"about-{key}-{theme}.svg")


PROJECTS = [
    ("Custom-Cursors-Linux", "primary", "JavaScript",
     "Converts Windows .ani cursor schemes into cursor themes for GNOME, KDE and XFCE, right in the browser."),
    ("Legion-Controller", "lily", "Python",
     "Linux app for Lenovo Legion laptops: 4-zone RGB keyboard, effects, profiles, battery and charging modes."),
    ("BeamNG-Livery-Maker", "blue", "JavaScript, Canvas",
     "Browser-based livery designer for BeamNG.drive that exports game-ready DDS skins."),
    ("Arona-SDDM-Login", "secondary", "QML",
     "Blue Archive's Arona as an SDDM login screen, which I updated for Qt 6."),
    ("AC-Print-Guide-Linux", "primary", "CUPS, docs",
     "Setup guide for printing to Algonquin College printers from Linux."),
    ("Portfolio-Website", "lily", "HTML, CSS, JS",
     "My portfolio, with two themes and anime.js animations."),
]


def project_card(theme, index, item):
    c = THEMES[theme]
    repo, role, lang, body = item
    svg = Svg(400, 188, f"{repo}: {body} Built with {lang}.")
    svg.rect(0, 0, 400, 188, 36, c["surface"])
    shape(svg, 358, 42, cookie(25, (9, 4, 7, 12, 2, 5)[index], (.08, .15, .1, .06, .16, .1)[index]),
          c[role + "Box"], 18 + index * 2, index % 2 == 1)
    arrow = c["on" + role.capitalize() + "Box"]
    svg.add(f'<path fill="none" stroke="{arrow}" stroke-width="3" stroke-linecap="round" '
            f'stroke-linejoin="round" d="M350 50L366 34M353 34H366V47"/>')
    size = 22
    while svg.measure(repo, size, 750, 100) > 296:
        size -= .5
    svg.text(26, 50, repo, size, c[role], 750, 100)
    svg.paragraph(26, 84, body, 15.5, c["onSurfaceVar"], 348, wght=420)
    chip_w = svg.measure(lang, 13.5, 600, 100) + 28
    svg.rect(24, 146, chip_w, 28, 14, c[role + "Box"])
    svg.text(38, 165, lang, 13.5, c["on" + role.capitalize() + "Box"], 600, 100)
    svg.save(f"project-{repo.lower()}-{theme}.svg")


TOOLS = [
    ("Languages", "primary", [("Python", "python"), ("Bash", "gnubash"), ("C", "c"), ("C++", "cplusplus"),
                              ("Java", "openjdk"), ("JavaScript", "javascript"), ("HTML5", "html5"),
                              ("CSS3", "css3"), ("MySQL", "mysql")]),
    ("Systems", "lily", [("Arch Linux", "archlinux"), ("Ubuntu", "ubuntu"), ("Windows", None),
                         ("KDE Plasma", "kde")]),
    ("Self-hosting", "blue", [("Docker", "docker"), ("Home Assistant", "homeassistant"),
                              ("Tailscale", "tailscale"), ("Jellyfin", "jellyfin"), ("Ollama", "ollama")]),
    ("Networking and tools", "secondary", [("Wireshark", "wireshark"), ("Packet Tracer", "cisco"),
                                           ("Git", "git"), ("VS Code", "vscodium")]),
]
WINDOWS_ICON = "M1 1h10.500v10.500H1zM12.500 1H23v10.500H12.500zM1 12.500h10.500V23H1zM12.500 12.500H23V23H12.500z"


def toolbox(theme, mobile):
    c = THEMES[theme]
    w = 420 if mobile else 840
    label = ". ".join(f"{g}: {', '.join(n for n, _ in items)}" for g, _, items in TOOLS)
    svg = Svg(w, 10, label)
    y = 0
    for group, role, items in TOOLS:
        # Chips are laid out first so the group container can be sized around them.
        x, cy, placed = 24, 56, []
        for name, slug in items:
            cw = svg.measure(name, 15, 600, 100) + 58
            if x + cw > w - 20:
                x, cy = 24, cy + 48
            placed.append((x, cy, cw, name, slug))
            x += cw + 8
        height = cy + 60
        svg.rect(0, y, w, height, 32, c["surface"])
        shape(svg, 34, y + 30, cookie(10, 4, .18), c[role], 10)
        svg.text(54, y + 36, group, 18, c[role], 750, 100)
        for px, py, cw, name, slug in placed:
            svg.rect(px, y + py, cw, 40, 20, c[role + "Box"])
            fg = c["on" + role.capitalize() + "Box"]
            if slug:
                size = 25 if slug in ("mysql", "cisco") else 18
                svg.icon(slug, px + 26 - size / 2, y + py + 20 - size / 2, size, fg)
            else:
                svg.add(f'<path fill="{fg}" transform="translate({px + 18} {y + py + 12}) scale(.667)" '
                        f'd="{WINDOWS_ICON}"/>')
            svg.text(px + 43, y + py + 25.5, name, 15, fg, 600, 100)
        y += height + 8
    svg.h = y - 8
    svg.save(f"toolbox{'-mobile' if mobile else ''}-{theme}.svg")


QUOTE = "“Programming isn't about what you know; it's about what you can figure out.”"


def quote(theme):
    c = THEMES[theme]
    svg = Svg(520, 176, QUOTE)
    svg.rect(0, 0, 520, 176, (56, 56, 56, 12), c["secondaryBox"])
    for i, line in enumerate(svg.wrap(QUOTE, 20, 470, 600, 100)):
        svg.text(260, 62 + i * 31, line, 20, c["onSecondaryBox"], 600, 100, anchor="middle")
    wave(svg, 190, 132, 140, c["primary"])
    emblem(svg, 70, 134, 22, "lily.jpg", cookie(22, 9, .07), c["lily"], 20)
    emblem(svg, 450, 134, 22, "butterfly.jpg", cookie(22, 4, .12), c["blue"], 18, True)
    svg.save(f"quote-{theme}.svg")


# --------------------------------------------------------------------- README
def picture(name, alt, width=None, mobile=False):
    attr = f' width="{width}"' if width else ""
    sources = []
    if mobile:
        for theme in ("dark", "light"):
            sources.append(f'<source media="(prefers-color-scheme: {theme}) and (max-width: 600px)" '
                           f'srcset="assets/{name}-mobile-{theme}.svg">')
    sources.append(f'<source media="(prefers-color-scheme: dark)" srcset="assets/{name}-dark.svg">')
    return (f'<picture>{"".join(sources)}<img src="assets/{name}-light.svg" '
            f'alt="{escape(alt, {chr(34): "&quot;"})}"{attr}></picture>')


def stat(base, theme):
    c = {k: v[1:] for k, v in THEMES[theme].items()}
    if base == "streak":
        return (f"https://streak-stats.demolab.com/?user={USER}&hide_border=true&border_radius=28"
                f"&background={c['surface']}&ring={c['primary']}&fire={c['lily']}"
                f"&currStreakNum={c['onSurface']}&sideNums={c['onSurface']}&currStreakLabel={c['primary']}"
                f"&sideLabels={c['blue']}&dates={c['onSurfaceVar']}&stroke={c['surfaceHigh']}")
    return (f"https://github-readme-stats.vercel.app/api/top-langs/?username={USER}&layout=compact"
            f"&hide_border=true&border_radius=28&card_width=320&bg_color={c['surface']}"
            f"&title_color={c['primary']}&text_color={c['onSurface']}")


def stat_picture(base, alt):
    amp = lambda url: url.replace("&", "&amp;")
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{amp(stat(base, "dark"))}">'
            f'<img src="{amp(stat(base, "light"))}" alt="{alt}" height="165"></picture>')


def centre(*parts):
    return '<p align="center">\n  ' + "\n  ".join(parts) + "\n</p>\n"


def heading(key):
    return f'<h2 align="center">{picture("header-" + key, SECTIONS[key][0], 420)}</h2>\n'


def readme(widths):
    out = ["<!-- Generated by generate.py: edit that file, then run it again. -->\n",
           centre(picture("hero", "Hi, I'm Arsh. Computer Engineering Technology student, IT support, "
                                  "Linux and self-hosting. " + TAGLINE, "100%", mobile=True)),
           centre(*(f'<a href="{url}">{picture("button-" + k, label, widths[k])}</a>'
                    for k, (label, _, url, _) in BUTTONS.items())),
           heading("about"),
           centre(*(picture("about-" + a[0], f"{a[1]}: {a[5]}", 400) for a in ABOUT)),
           heading("projects"),
           centre(*(f'<a href="https://github.com/{USER}/{r}">'
                    f'{picture("project-" + r.lower(), f"{r}: {body} Built with {lang}.", 400)}</a>'
                    for r, _, lang, body in PROJECTS)),
           '<p align="center">\n  <b>Self-hosted (private repos):</b> Fairy, a local voice assistant with a '
           'custom "Hey Fairy" wake word and 35+ smart-home and server tools · an offline Wikipedia with an '
           '"Ask" feature · an AI music-genre tagger · Lumen, a custom browser new tab.\n</p>\n',
           heading("toolbox"),
           centre(picture("toolbox", ". ".join(f"{g}: {', '.join(n for n, _ in i)}" for g, _, i in TOOLS),
                          "100%", mobile=True)),
           heading("stats"),
           centre(stat_picture("streak", "GitHub streak"), stat_picture("langs", "Top languages")),
           centre(picture("quote", QUOTE, 520)),
           '<p align="center"><sub>Lily and butterfly art cropped from official <i>Wuthering Waves</i> art '
           '© Kuro Games · <a href="art/CREDITS.md">credits</a></sub></p>\n']
    (ROOT / "README.md").write_text("\n".join(out))


def main():
    for old in OUT.glob("*.svg"):
        old.unlink()
    widths = {}
    for theme in THEMES:
        for mobile in (False, True):
            hero(theme, mobile)
            toolbox(theme, mobile)
        for key in BUTTONS:
            widths[key] = button(theme, key)
        for key in SECTIONS:
            header(theme, key)
        for item in ABOUT:
            about_card(theme, item)
        for i, item in enumerate(PROJECTS):
            project_card(theme, i, item)
        quote(theme)
    readme(widths)
    total = sum(f.stat().st_size for f in OUT.glob("*.svg"))
    print(f"{len(list(OUT.glob('*.svg')))} SVGs, {total / 1024:.0f} KiB")


if __name__ == "__main__":
    main()
