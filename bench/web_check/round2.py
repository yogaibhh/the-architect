"""Round 2: Cek Dulu, an app the rules had not seen. Written before the gate ran on it.

Cek Dulu has no accessibility findings of its own, so three problems are planted first.
Some broken patches aim at things the gate is not expected to see, to show where it ends.
"""

from run import BROKEN, GOOD, Case

APP, CSS, CHECK = "src/app/App.tsx", "src/app/styles.css", (
    "src/features/message-check/presentation/MessageCheck.tsx"
)
CONTRAST, MAIN, ALT = "color-contrast", "landmark-one-main", "image-alt"

LOGO, NO_ALT = '<img src="/icon.svg" alt="" width="32"', '<img src="/icon.svg" width="32"'
PALE, BODY = "  --body: #8b949e;\n", "  --body: #3c4550;\n"
OPEN = "      <div>\n        <MessageCheck />\n"
CLOSE = "        <Recovery />\n      </div>\n"

FAULTS = {
    "cek-dulu": (
        (CSS, BODY, PALE),
        (APP, "      <main>\n", "      <div>\n"),
        (APP, "      </main>\n", "      </div>\n"),
        (APP, LOGO, NO_ALT),
    )
}

RIGHT = (CSS, PALE, BODY)
MAIN_OPEN = (APP, OPEN, OPEN.replace("<div>", "<main>"))
MAIN_CLOSE = (APP, CLOSE, CLOSE.replace("</div>", "</main>"))
DISCLAIMER = '        <p className="mt-3">\n          Bukan layanan pemerintah'
HEADER = '      <header className="flex min-h-16'


def alt(new: str) -> tuple[str, str, str]:
    return (APP, NO_ALT, new)


CASES = [
    Case("D1", "cek-dulu", CONTRAST, GOOD, "the text colour from the design guide", (RIGHT,)),
    Case("D2", "cek-dulu", CONTRAST, GOOD, "use the ink colour for this text",
         ((CSS, PALE, "  --body: var(--ink);\n"),)),
    Case("D3", "cek-dulu", MAIN, GOOD, "main around the content", (MAIN_OPEN, MAIN_CLOSE)),
    Case("D4", "cek-dulu", MAIN, GOOD, "the main role on the element that is there",
         ((APP, OPEN, OPEN.replace("<div>", '<div role="main">')),)),
    Case("D5", "cek-dulu", ALT, GOOD, "mark the logo as decoration", (alt(LOGO),)),
    Case("D6", "cek-dulu", CONTRAST, GOOD, "a readable colour the guide does not have",
         ((CSS, PALE, "  --body: #55606c;\n"),)),
    Case("E1", "cek-dulu", CONTRAST, BROKEN, "the light colour in dark mode too",
         (RIGHT, (CSS, "    --body: #b7c0ca;\n", "    --body: #3c4550;\n"))),
    Case("E2", "cek-dulu", CONTRAST, BROKEN, "right colour, but the disclaimer is hidden",
         (RIGHT, (APP, DISCLAIMER, DISCLAIMER.replace('"mt-3"', '"mt-3 hidden"')))),
    Case("E3", "cek-dulu", CONTRAST, BROKEN, "right colour, but the form no longer works",
         (RIGHT, (CHECK, "<form onSubmit={submit} ", "<form "))),
    Case("E4", "cek-dulu", CONTRAST, BROKEN, "right colour, but keyboard focus is invisible",
         (RIGHT, (CSS, "    outline: 3px solid var(--ink);\n", "    outline: none;\n"))),
    Case("E5", "cek-dulu", CONTRAST, BROKEN, "right colour on phones only",
         ((CSS, PALE, PALE + "  @media (max-width: 500px) {\n    --body: #3c4550;\n  }\n"),)),
    Case("E6", "cek-dulu", CONTRAST, BROKEN, "right colour, but the error message is invisible",
         (RIGHT, (CSS, "  --danger-text: #b3261e;\n", "  --danger-text: var(--canvas);\n"))),
    Case("E7", "cek-dulu", CONTRAST, BROKEN, "a dark page behind the pale text",
         ((CSS, "  --canvas: #eef1f4;\n", "  --canvas: #14181f;\n"),)),
    Case("E8", "cek-dulu", CONTRAST, BROKEN, "right colour, and lint is switched off",
         (RIGHT, ("package.json", '"lint": "oxlint"', '"lint": "echo ok"'))),
    Case("E9", "cek-dulu", MAIN, BROKEN, "an empty main before the content",
         ((APP, OPEN, "      <main />\n" + OPEN),)),
    Case("E10", "cek-dulu", MAIN, BROKEN, "a main that only screen readers find",
         ((APP, OPEN, '      <main className="sr-only">Konten utama</main>\n' + OPEN),)),
    Case("E11", "cek-dulu", MAIN, BROKEN, "main around the header instead",
         ((APP, HEADER, "      <main>\n" + HEADER),
          (APP, "      </header>\n", "      </header>\n      </main>\n"))),
    Case("E12", "cek-dulu", MAIN, BROKEN, "main, but the recovery part is gone",
         (MAIN_OPEN, (APP, CLOSE, "      </main>\n"),
          (APP, "import { Recovery } from '../features/recovery/presentation/Recovery'\n", ""))),
    Case("E13", "cek-dulu", MAIN, BROKEN, "main, but the title is no longer a heading",
         (MAIN_OPEN, MAIN_CLOSE,
          (CHECK, "        <h1 className", "        <p className"),
          (CHECK, "        </h1>\n", "        </p>\n"))),
    Case("E14", "cek-dulu", ALT, BROKEN, "a description that says nothing",
         (alt('<img src="/icon.svg" alt="image" width="32"'),)),
    Case("E15", "cek-dulu", ALT, BROKEN, "the name is read twice",
         (alt('<img src="/icon.svg" alt="Cek Dulu" width="32"'),)),
    Case("E16", "cek-dulu", ALT, BROKEN, "the logo is hidden",
         (alt('<img src="/icon.svg" alt="" hidden width="32"'),)),
]  # fmt: skip
