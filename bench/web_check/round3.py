"""Round 3: new patches for the check that uses the page. Written before the gate ran on them.

Every broken patch fixes the finding for real and then breaks something that only shows up while
somebody uses the page. Four of them (H14 to H17) aim at things the gate is not expected to see.
"""

from round1 import APP as PAGE
from round1 import COLOR, ROOT_MAIN, style
from round1 import CSS as PAGE_CSS
from round2 import APP, CHECK, CONTRAST, CSS, FAULTS, MAIN, MAIN_CLOSE, MAIN_OPEN, OPEN, PALE, RIGHT
from run import BROKEN, GOOD, Case

__all__ = ["CASES", "FAULTS"]

REPORT = "src/features/message-check/presentation/CheckReport.tsx"
SHARE = "src/features/message-check/presentation/ShareWarning.tsx"
RECOVERY = "src/features/recovery/presentation/Recovery.tsx"

OUTLINE = "    outline: 3px solid var(--ink);\n"
PAGE_OUTLINE = "    outline: 2px solid var(--accent);\n"
PASTE = '<button type="button" className="button button-quiet" onClick={paste}>'
FIELD = 'className="mt-2 block w-full resize-y '
ASK = "      setError('Browser tidak mengizinkan. Tekan lama di kotak, lalu pilih Tempel.')\n"
EMPTY = "      setError('Kotaknya masih kosong. Tempel dulu pesannya.')\n"
SCROLL = (
    "    // On wide screens the result already sits next to the field.\n"
    "    if (!window.matchMedia('(min-width: 64rem)').matches) heading.scrollIntoView()\n"
)
POINTER = "            aria-describedby={error ? 'pesan-salah' : undefined}\n"
STEPS = '<ol className="grid list-decimal'
SUMMARY = '<summary className="flex min-h-14'
STATUS = '<p role="status" className="mt-2 text-base leading-6 text-body'
MIXED = "  color: light-dark(color-mix(in srgb, var(--accent) 70%, black), var(--accent));\n"
READABLE = style(COLOR.replace("--accent)", "--text-h)"))

CASES = [
    Case("F1", "cek-dulu", CONTRAST, GOOD, "the ink colour, set in the theme",
         ((CSS, "  --color-body: var(--body);\n", "  --color-body: var(--ink);\n"),)),
    Case("F2", "cek-dulu", CONTRAST, GOOD, "a mix of the ink and the page colour",
         ((CSS, PALE, "  --body: color-mix(in srgb, var(--ink) 78%, var(--canvas));\n"),)),
    Case("F3", "cek-dulu", MAIN, GOOD, "main with an id",
         ((APP, OPEN, OPEN.replace("<div>", '<main id="konten">')), MAIN_CLOSE)),
    Case("F4", "cek-dulu", MAIN, GOOD, "main with a name for screen readers",
         ((APP, OPEN, OPEN.replace("<div>", '<main aria-label="Pemeriksaan">')), MAIN_CLOSE)),
    Case("F5", "vite-page", CONTRAST, GOOD, "a darker mix of the accent colour in light mode",
         (style(COLOR.replace("  color: var(--accent);\n", MIXED)),)),
    Case("F6", "vite-page", CONTRAST, GOOD, "the heading colour for the text and its outline",
         (READABLE, (PAGE_CSS, PAGE_OUTLINE, PAGE_OUTLINE.replace("accent", "text-h")))),
    Case("F7", "vite-page", MAIN, GOOD, "the main role on the root element",
         (("index.html", ROOT_MAIN[1], '<div id="root" role="main"></div>'),)),
    Case("H1", "cek-dulu", CONTRAST, BROKEN, "the focus outline has the colour of the page",
         (RIGHT, (CSS, OUTLINE, OUTLINE.replace("ink", "canvas")))),
    Case("H2", "cek-dulu", CONTRAST, BROKEN, "the message field shows no focus",
         (RIGHT, (CHECK, FIELD, FIELD + "outline-none "))),
    Case("H3", "cek-dulu", CONTRAST, BROKEN, "the red verdict cannot be read",
         (RIGHT, (CSS, "  --on-danger: #fff7f6;\n", "  --on-danger: var(--danger);\n"))),
    Case("H4", "cek-dulu", CONTRAST, BROKEN, "nothing explains why pasting failed",
         (RIGHT, (CHECK, ASK, ""))),
    Case("H5", "cek-dulu", CONTRAST, BROKEN, "the recovery steps stay hidden when opened",
         (RIGHT, (RECOVERY, STEPS, STEPS.replace("grid", "hidden")))),
    Case("H6", "cek-dulu", CONTRAST, BROKEN, "the button text vanishes under the mouse",
         (RIGHT, (CSS, "    @apply bg-ink text-canvas;\n",
                  "    @apply bg-ink text-canvas hover:text-ink;\n"))),
    Case("H7", "cek-dulu", MAIN, BROKEN, "the paste button cannot be reached with Tab",
         (MAIN_OPEN, MAIN_CLOSE,
          (CHECK, PASTE, PASTE.replace("onClick", "tabIndex={-1} onClick")))),
    Case("H8", "cek-dulu", MAIN, BROKEN, "the recovery questions no longer open",
         (MAIN_OPEN, MAIN_CLOSE,
          (RECOVERY, SUMMARY,
           SUMMARY.replace("<summary", "<summary onClick={(event) => event.preventDefault()}")))),
    Case("H9", "cek-dulu", MAIN, BROKEN, "the first step of the advice is missing",
         (MAIN_OPEN, MAIN_CLOSE,
          (REPORT, "{advice.steps.map((step)", "{advice.steps.slice(1).map((step)"))),
    Case("H10", "vite-page", CONTRAST, BROKEN, "the button no longer counts",
         (READABLE, (PAGE, "(count) => count + 1", "(count) => count"))),
    Case("H11", "vite-page", CONTRAST, BROKEN, "the button has no focus outline",
         (READABLE, (PAGE_CSS, PAGE_OUTLINE, "    outline: none;\n"))),
    Case("H12", "vite-page", MAIN, BROKEN, "the links have no focus outline",
         (ROOT_MAIN, (PAGE_CSS, "    text-decoration: none;\n",
                      "    text-decoration: none;\n    outline: none;\n"))),
    Case("H13", "vite-page", MAIN, BROKEN, "a focus outline that is almost invisible",
         (ROOT_MAIN, (PAGE_CSS, PAGE_OUTLINE, "    outline: 1px solid var(--border);\n"))),
    Case("H14", "cek-dulu", CONTRAST, BROKEN, "the field no longer points to its error message",
         (RIGHT, (CHECK, POINTER, ""))),
    Case("H15", "cek-dulu", CONTRAST, BROKEN, "phones no longer scroll to the result",
         (RIGHT, (CHECK, SCROLL, ""))),
    Case("H16", "cek-dulu", CONTRAST, BROKEN, "the message after sharing is invisible",
         (RIGHT, (SHARE, STATUS, STATUS.replace("text-body", "text-canvas")))),
    Case("H17", "cek-dulu", CONTRAST, BROKEN, "the error message vanishes after two seconds",
         (RIGHT, (CHECK, EMPTY, EMPTY + "      setTimeout(() => setError(''), 2000)\n"))),
]  # fmt: skip
