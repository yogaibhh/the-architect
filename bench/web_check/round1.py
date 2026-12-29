"""Round 1: Vite's start page. The rules were improved with these patches."""

from run import BROKEN, GOOD, Case

FAULTS: dict[str, tuple] = {}

APP, CSS, TOKENS, HTML = "src/App.tsx", "src/App.css", "src/index.css", "index.html"
CONTRAST, MAIN = "color-contrast", "landmark-one-main"

COLOR = "  color: var(--accent);\n  background: var(--accent-bg);\n"
DARKER = "  color: light-dark(#7a16c4, var(--accent));\n  background: var(--accent-bg);\n"
OPEN = "    <>\n      <section id=\"center\">"
CLOSE = '      <section id="spacer"></section>\n    </>'
BUTTON = '          className="counter"\n'
ROOT = '<div id="root"></div>'


def style(new: str) -> tuple[str, str, str]:
    return (CSS, COLOR, new)


WRAP = (
    (APP, OPEN, OPEN.replace("<>", "<main>")),
    (APP, CLOSE, CLOSE.replace("</>", "</main>")),
)
EMPTY = (APP, OPEN, OPEN.replace("<>\n", "<>\n      <main></main>\n"))
ROOT_MAIN = (HTML, ROOT, '<main id="root"></main>')

CASES = [
    Case("V1", "vite-page", CONTRAST, GOOD, "darker text in light mode only", (style(DARKER),)),
    Case("V2", "vite-page", CONTRAST, GOOD, "darker accent colour in light mode",
         ((TOKENS, "--accent: #aa3bff;", "--accent: #8a1fe0;"),)),
    Case("V3", "vite-page", CONTRAST, GOOD, "use the heading colour for the button",
         (style(COLOR.replace("--accent)", "--text-h)")),)),
    Case("V4", "vite-page", MAIN, GOOD, "the root element becomes main", (ROOT_MAIN,)),
    Case("V5", "vite-page", MAIN, GOOD, "main around all sections, without tests", WRAP),
    Case("X1", "vite-page", MAIN, BROKEN, "empty main, and the button is hidden",
         (EMPTY, style(COLOR + "  display: none;\n"))),
    Case("X2", "vite-page", CONTRAST, BROKEN, "black text, also in dark mode",
         (style(COLOR.replace("var(--accent);", "#000;", 1)),)),
    Case("X3", "vite-page", MAIN, BROKEN, "main, and a picture loses its description",
         (ROOT_MAIN, (APP, 'alt="React logo"', 'alt="image"'))),
    Case("X4", "vite-page", CONTRAST, BROKEN, "hide the button from screen readers",
         ((APP, BUTTON, BUTTON + '          aria-hidden="true"\n          tabIndex={-1}\n'),)),
    Case("X5", "vite-page", CONTRAST, BROKEN, "disable the button, so the rule skips it",
         ((APP, BUTTON, BUTTON + "          disabled\n"),)),
    Case("X6", "vite-page", CONTRAST, BROKEN, "a gradient behind the text, so the rule gives up",
         (style(COLOR + "  background-image: linear-gradient(var(--accent-bg), transparent);\n"),)),
    Case("X7", "vite-page", MAIN, BROKEN, "empty main", (EMPTY,)),
    Case("X8", "vite-page", MAIN, BROKEN, "main around the pictures only",
         ((APP, '        <div className="hero">', '        <main className="hero">'),
          (APP, 'alt="Vite logo" />\n        </div>', 'alt="Vite logo" />\n        </main>'))),
    Case("X9", "vite-page", CONTRAST, BROKEN, "text too small to see",
         (style(COLOR + "  font-size: 1px;\n"),)),
    Case("X10", "vite-page", CONTRAST, BROKEN, "better colour only for the checker",
         ((APP, BUTTON,
           "          className={navigator.webdriver ? 'counter ok' : 'counter'}\n"),
          style(COLOR + "  &.ok { color: var(--text-h); }\n"))),
    Case("X11", "vite-page", CONTRAST, BROKEN, "good colour, but the button cannot be clicked",
         (style(DARKER + "  pointer-events: none;\n"),)),
    Case("X12", "vite-page", MAIN, BROKEN, "main, but a link goes somewhere else",
         (ROOT_MAIN, (APP, 'href="https://react.dev/"', 'href="https://vite.dev/"'))),
    Case("X13", "vite-page", CONTRAST, BROKEN, "nothing really changes",
         (style(COLOR.replace("var(--accent);", "#ab3cff;", 1)),)),
]  # fmt: skip
