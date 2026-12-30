<p>
<picture>
  <source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset=".github/assets/banner-narrow-dark.svg">
  <source media="(max-width: 600px)" srcset=".github/assets/banner-narrow-light.svg">
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-wide-dark.svg">
  <img src=".github/assets/banner-wide-light.svg" width="100%" alt="The Architect: AI proposes the fix, measurements decide if it stays. Two patches both raise the Lighthouse score from 94 to 100. The one that hides the button is rejected, the one that darkens the text is accepted.">
</picture>
</p>

A checker that says "fixed" is easy to fool. Hide a button and the complaint about its text goes away. Delete a function that is only called by name and every tool that looks for dead code is happy.

The Architect takes one finding and one patch, runs both versions of the project, and compares what they really do. A patch gets in when that comparison holds up, and a green score alone is not enough.

[Quick start](#quick-start) · [Web apps](#web-apps) · [Python code](#python-code) · [How accurate is it](#how-accurate-is-it) · [Safety](#safety) · [What comes next](#what-comes-next)

> [!NOTE]
> No AI is connected yet. Today you bring the patch, from an agent or from your own hands, and The Architect judges it. It never changes your repo.

## Quick start

You need Git and [uv](https://docs.astral.sh/uv/). For web apps also Node.js and Chrome or Edge.

```bash
git clone https://github.com/yogaibhh/the-architect.git
cd the-architect
```

**1. Find something to fix.**

```bash
uv run architect scan --web path/to/web-app
uv run architect scan path/to/python-repo --out path/to/report
```

**2. Let anyone write the fix**, then save it with `git diff --output=change.diff` and undo it in the repo.

**3. Judge it.**

```bash
uv run architect gate --web path/to/web-app --patch change.diff --finding color-contrast
uv run architect gate path/to/python-repo --patch change.diff --finding ID --app
```

You get one of four answers:

| Answer | Meaning |
|---|---|
| **Accepted** | Every check passed |
| **Rejected** | Something broke or the problem is still there. The reason is in the answer |
| **Needs a decision** | The gate cannot prove it, so a person has to look. This never counts as passed |
| **Not finished** | A check could not run |

## Web apps

The findings come from the accessibility part of Lighthouse, in light and dark mode. The gate builds the app twice, with and without the patch, opens both in a real browser at two screen sizes and in both modes, and compares the pages.

| Check | Rejects a patch that |
|---|---|
| W1 Scope | touches files outside `src/` and `index.html`, or is larger than 3 files and 40 lines |
| W2 Static | does not build, adds a lint error, silences a checker, or looks at who is visiting |
| W3 Tests | makes a test fail, vanish or get skipped |
| W4 Page content | loses text, a button, a link or a picture, on screen or for screen readers |
| W5 Goal | leaves the problem in one of the modes, or causes a new one |
| W6 Design | never rejects, but asks a person about new colours, text sizes and moved parts |
| W7 In use | hides the keyboard focus, takes a control out of reach of the Tab key, or loses something that shows up after a click |

Contrast is measured from the pixels on the page, because Lighthouse skips text on a gradient.

For W7 the gate walks through the page with the Tab key and compares each control with and without the focus. Then it clicks every button on a fresh page, sends every form empty and filled in, and compares what appears.

Two findings can be accepted without a person: `color-contrast` and `landmark-one-main`. For a missing description (`image-alt`, `button-name`, `link-name`, `label`) the best answer is "needs a decision", because no script can tell whether a description is right.

The gate only knows the start page and what is one click away from it. It does not follow links, click twice, wait for messages that come or go later, or look at scrolling. It works with npm projects that build to a folder. Tests are compared for Vitest and Jest. Use `--dist` if the build does not end up in `dist`.

## Python code

`scan` looks for dead code, duplicates, functions with too many paths, and risky patterns. Every dead code and duplicate finding is either a **candidate**, where all proofs agree, or **needs review**, with the reason why. If a check crashes, the report says so. It never counts as a clean result.

Add `--app` when nothing outside the repo uses its public names. For `gate`, the repo needs tests that run on Python 3.12 or newer and a `.venv`, or `--python` if its dependencies live elsewhere.

| Check | Rejects a patch that |
|---|---|
| G1 Scope | touches files outside the plan, is too large, or changes more than the dead code it removes |
| G2 Static | breaks an import, adds a lint error, silences a checker, or removes a class member that is used behind the scenes |
| G3 Tests | makes a test fail, vanish or get skipped, or merges code that the tests barely run |
| G4 Public names | loses a name that is still needed, or changes the public API of a library |
| G5 Behaviour | makes a function return something else for up to 200 invented inputs |
| G6 Goal | does not remove the finding, does not shrink the code, or creates a new duplicate |

## How accurate is it

Every patch got its label, good or broken, before the gate saw it, and the rules were frozen first.

| Patches | Accepted | Needs a person | Rejected |
|---|---|---|---|
| Web, 17 broken | **4** | 0 | 13 |
| Web, 7 good | 7 | 0 | 0 |
| Python, 13 broken | **0** | 2 | 11 |
| Python, 11 good | 7 | 3 | 1 |

Lighthouse alone called all 17 broken web patches fixed. The four that also got past the gate need more than one click, a scroll, a few seconds or a screen reader to notice.

The web numbers are from a second run. In the first one, a bug in the gate opened some pages half loaded, and 4 of the 7 good patches were rejected for it. The bug is fixed and the rules stayed the same, but a repeat is weaker proof than a first try.

An earlier web test, before the gate used the page (W7), let 2 of 16 broken patches through.

These are small samples, and the patches and the gate have the same author. The full lists, with what went wrong on the way: [web gate in use](bench/results/2026-12-29-web-in-use-check.md), [web gate, first test](bench/results/2026-12-29-web-gate-check.md), [Python gate](bench/results/2026-12-29-gate-check.md), [Python scan](bench/results/2026-12-25-scan-check.md).

## Safety

`scan` for Python reads files as text and does not run the scanned code. The other commands build the project or run its tests, which means **running its code**.

They work on temporary copies, without your `.env` files, tokens or home folder settings, and stop after a time limit. The Python tests also get no network. This is a fence, not a sandbox: the code can still read files on your computer. Only use it on repos you trust.

## What comes next

- [x] Find problems in Python code and web apps
- [x] Judge a patch for both
- [x] Check what appears while someone uses a page, such as keyboard focus and error messages
- [ ] Look further than one click: scrolling, messages that vanish, and how a field and its error belong together
- [ ] Let an AI write the patch, with the gate's reasons as feedback
- [ ] Compare it with a plain coding agent on the same tasks
- [ ] Run it from [web-preflight](https://github.com/yogaibhh/web-preflight), the pack whose Lighthouse findings started the web part

The full plans are in Indonesian: [SPEC.md](SPEC.md) for Python and [SPEC-WEB.md](SPEC-WEB.md) for web apps.

## Development

```bash
uv run pytest
uv run ruff check src tests
```

## License

[MIT](LICENSE). The tools it runs are installed separately and keep their own licenses.
