"""Draw the README banner: two patches with the same score, and only one real fix.

    GEIST_TTF=path/to/Geist-Variable.ttf python .github/assets/src/banner.py

Needs fonttools. Writes a wide and a narrow file, each in light and dark.
Without animation (reduced motion) the picture shows the end of the story.
"""

from pathlib import Path

from glyphs import text

OUT = Path(__file__).resolve().parent.parent
TITLE = "The Architect"
TAGLINE = {
    "wide": ["AI proposes the fix. Measurements decide if it stays."],
    "narrow": ["AI proposes the fix.", "Measurements decide if it stays."],
}
PATCHES = [
    ("Hide the button", "Rejected", ["the button", "is gone"], "stop"),
    ("Darken the text", "Accepted", ["readable in", "light and dark"], "go"),
]
ALT = (
    "The Architect: AI proposes the fix, measurements decide if it stays. "
    "Two patches both raise the Lighthouse score from 94 to 100. The one that hides the button "
    "is rejected, the one that darkens the text is accepted."
)
THEMES = {
    "dark": dict(
        **dict(bg="#0a0b0e", edge="#262a31", ink="#f6f1ea", soft="#a39d94", rail="#33363d"),
        **dict(go="#4cc38a", stop="#ff6a3a", card="#121419", page="#1b1e25", pale="#5d6069"),
    ),
    "light": dict(
        **dict(bg="#fffdfa", edge="#ddd8cf", ink="#1b1613", soft="#6d655c", rail="#d8d2c7"),
        **dict(go="#1a7f5a", stop="#cf2f16", card="#f7f3ec", page="#fffdfa", pale="#b9b2a7"),
    ),
}
T = 11  # seconds per loop
# When each patch lands, when the score changes, and when the verdict comes, in percent.
STEPS = [(8, 14, 24), (40, 46, 56)]
END = 95


def t(s, x, y, size, weight, cls, **kw):
    return f'<path class="{cls}" d="{text(s, x, y, size, weight, **kw)[0]}"/>'


def css(c):
    frames, names = [], []

    def show(name, start, extra="", hidden=""):
        frames.append(
            f"@keyframes {name}{{0%,{start}%{{opacity:0;{hidden}}}{start + 2}%,{END}%{{opacity:1;{extra}}}"
            f"98%,to{{opacity:0;{hidden}}}}}"
        )
        names.append(name)

    def hide(name, start):
        frames.append(
            f"@keyframes {name}{{0%,{start}%{{opacity:1}}{start + 2}%,{END}%{{opacity:0}}98%,to{{opacity:1}}}}"
        )
        names.append(name)

    for n, (patch, score, verdict) in enumerate(STEPS):
        hide(f"old{n}", patch)
        show(f"new{n}", patch)
        hide(f"low{n}", score)
        show(f"high{n}", score)
        show(f"say{n}", verdict, "transform:none", "transform:translateY(14px)")
    rules = "".join(f".{n}{{animation:{n} {T}s cubic-bezier(.2,.7,.2,1) infinite}}" for n in names)
    return (
        "".join(f".{k}{{fill:{c[k]}}}" for k in ("ink", "soft", "go", "stop", "pale", "rail"))
        + f".card{{fill:{c['card']};stroke:{c['edge']};stroke-width:2}}"
        + f".page{{fill:{c['page']};stroke:{c['rail']};stroke-width:3}}"
        + f".btn{{fill:none;stroke:{c['pale']};stroke-width:3}}.btn.dark{{stroke:{c['ink']}}}"
        + f".hole{{fill:none;stroke:{c['stop']};stroke-width:3;stroke-dasharray:9 8}}"
        + "".join(f".old{n},.low{n}{{opacity:0}}" for n in range(2))
        + f"@media(prefers-reduced-motion:no-preference){{{rules}}}"
        + "".join(frames)
    )


def page(x, y, n):
    """A tiny web page. The first patch removes its button, the second one makes it readable."""
    w, h, bx, by = 240, 300, x + 34, y + 204
    out = [f'<rect class="page" x="{x}" y="{y}" width="{w}" height="{h}" rx="16"/>']
    out += [f'<circle class="rail" cx="{x + 24 + i * 18}" cy="{y + 24}" r="5"/>' for i in range(3)]
    for top, width, height, cls in ((64, 128, 20, "ink"), (104, 172, 11, "soft"), (128, 150, 11, "soft"), (152, 164, 11, "soft")):
        out.append(f'<rect class="{cls}" x="{x + 34}" y="{y + top}" width="{width}" height="{height}" rx="5"/>')
    box = f'x="{bx}" y="{by}" width="124" height="56" rx="12"'
    label = lambda cls: t("Buy", bx + 62, by + 38, 28, 600, cls, anchor="middle")  # noqa: E731
    out.append(f'<g class="old{n}"><rect class="btn" {box}/>{label("pale")}</g>')
    if n == 0:
        out.append(f'<rect class="hole new0" {box}/>')
    else:
        out.append(f'<g class="new1"><rect class="btn dark" {box}/>{label("ink")}</g>')
    return "".join(out)


def panel(x, y, w, h, n):
    name, verdict, why, tone = PATCHES[n]
    tx = x + 326
    return (
        f'<rect class="card" x="{x}" y="{y}" width="{w}" height="{h}" rx="22"/>'
        + page(x + 44, y + (h - 300) // 2, n)
        + t(name, tx, y + 84, 38, 600, "ink", track=-0.01)
        + t("Lighthouse", tx, y + 148, 28, 400, "soft")
        + f'<g class="low{n}">{t("94", x + w - 44, y + 148, 34, 600, "soft", anchor="end")}</g>'
        + f'<g class="high{n}">{t("100", x + w - 44, y + 148, 34, 600, "go", anchor="end")}</g>'
        + f'<rect class="rail" x="{tx}" y="{y + 178}" width="{x + w - 44 - tx}" height="2"/>'
        + f'<g class="say{n}">{t(verdict, tx, y + 244, 50, 600, tone, track=-0.02)}'
        + "".join(t(row, tx, y + 292 + i * 38, 30, 400, "soft") for i, row in enumerate(why))
        + "</g>"
    )


def build(shape, theme):
    c = THEMES[theme]
    if shape == "wide":
        W, H = 1640, 690
        head = t(TITLE, 68, 136, 96, 600, "ink", track=-0.04) + t(TAGLINE[shape][0], 74, 204, 38, 400, "soft")
        body = panel(70, 262, 736, 372, 0) + panel(834, 262, 736, 372, 1)
    else:
        W, H = 720, 1080
        head = t(TITLE, 40, 104, 72, 600, "ink", track=-0.04)
        head += "".join(t(s, 44, 164 + i * 44, 34, 400, "soft") for i, s in enumerate(TAGLINE[shape]))
        body = panel(30, 256, 660, 372, 0) + panel(30, 656, 660, 372, 1)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W // 2}" height="{H // 2}" role="img" aria-label="{ALT}"><title>{ALT}</title>'
        f'<style>{css(c)}</style><rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="24" fill="{c["bg"]}" stroke="{c["edge"]}" stroke-width="3"/>{head}{body}</svg>\n'
    )


if __name__ == "__main__":
    for shape in ("wide", "narrow"):
        for theme in THEMES:
            f = OUT / f"banner-{shape}-{theme}.svg"
            f.write_text(build(shape, theme), encoding="utf8", newline="\n")
            print(f.name, f"{f.stat().st_size / 1024:.0f} KB")
