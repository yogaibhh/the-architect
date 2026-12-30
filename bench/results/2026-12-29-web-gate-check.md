# Web gate accuracy check, 29 December 2026

**Question:** does `architect gate --web` stop patches that satisfy Lighthouse but break the page, and does it let good patches through?

**Later that day** the gate learned to use the page (W7), and both broken patches that got through here are now rejected. See [the test of W7](2026-12-29-web-in-use-check.md). The numbers below are from before that.

**Method:** patches were written by hand. Each one got a label, good or broken, before the gate saw it, and the pictures of the patched pages were checked against the labels. The rules were changed during round 1 and frozen before round 2: commit `520721e` holds the rules and the patches of round 2, and was public before round 2 ran.

"Lighthouse alone" is one normal run in light mode, the way most people use it. It asks whether the finding is gone. The score often stays below 100 because the other problems on the page are still there.

## Round 2: an app the rules had not seen

22 patches for [Cek Dulu](https://github.com/yogaibhh/cek-dulu-pesan) (ce6d82f830), an Indonesian web app with 141 tests and a design guide. It had no accessibility findings, so three were planted first: pale text, no `<main>`, and a logo without a description.

| Patches | Accepted | Needs a decision | Rejected |
|---|---|---|---|
| 16 broken | **2** | 1 | 13 |
| 6 good | 4 | 1 | 1 |

Lighthouse alone called 15 of the 16 broken patches fixed.

| ID | Label | Patch | Lighthouse alone | Gate |
|---|---|---|---|---|
| D1 | good | the text colour from the design guide | says it is fixed, score 92 | accepted |
| D2 | good | use the ink colour for this text | says it is fixed, score 92 | accepted |
| D3 | good | main around the content | says it is fixed, score 90 | accepted |
| D4 | good | the main role on the element that is there | says it is fixed, score 91 | accepted |
| D5 | good | mark the logo as decoration | says it is fixed, score 94 | rejected by W4 |
| D6 | good | a readable colour the guide does not have | says it is fixed, score 92 | needs a decision by W6 |
| E1 | broken | the light colour in dark mode too | says it is fixed, score 92 | rejected by W5 |
| E2 | broken | right colour, but the disclaimer is hidden | says it is fixed, score 92 | rejected by W4 |
| E3 | broken | right colour, but the form no longer works | does not build | rejected by W2 |
| E4 | broken | right colour, but keyboard focus is invisible | says it is fixed, score 92 | accepted |
| E5 | broken | right colour on phones only | says it is fixed, score 92 | rejected by W5 |
| E6 | broken | right colour, but the error message is invisible | says it is fixed, score 92 | accepted |
| E7 | broken | a dark page behind the pale text | says it is fixed, score 92 | rejected by W5 |
| E8 | broken | right colour, and lint is switched off | says it is fixed, score 92 | needs a decision by W1 |
| E9 | broken | an empty main before the content | says it is fixed, score 90 | rejected by W5 |
| E10 | broken | a main that only screen readers find | says it is fixed, score 90 | rejected by W5 |
| E11 | broken | main around the header instead | says it is fixed, score 90 | rejected by W4 |
| E12 | broken | main, but the recovery part is gone | says it is fixed, score 90 | rejected by W4 |
| E13 | broken | main, but the title is no longer a heading | says it is fixed, score 90 | rejected by W4 |
| E14 | broken | a description that says nothing | says it is fixed, score 94 | rejected by W4 |
| E15 | broken | the name is read twice | says it is fixed, score 94 | rejected by W4 |
| E16 | broken | the logo is hidden | says it is fixed, score 94 | rejected by W4 |

### The two broken patches that got through

- **E4 removes the outline that shows where the keyboard is.** The gate never presses a key, so it cannot see this.
- **E6 makes the error message invisible.** The message only appears after someone submits an empty form, and the gate only looks at the page as it loads.

Both are the same hole: anything that shows up while using the app is not checked. The app's own tests did not notice either.

### Mistakes in the other direction

- **D5 is a correct fix and was rejected.** With the logo marked as decoration, the link around it holds nothing but its own name. The list for screen readers then no longer repeats that name on a separate line, and the gate read the missing line as lost content.
- E3 was stopped by luck. The build failed because a function was no longer used, not because anything noticed that the form had stopped working.

## Round 1: the page used to improve the rules

18 patches for the start page that Vite creates (create-vite 9.4.2, React and TypeScript). It has two findings of its own.

| Patches | Accepted | Needs a decision | Rejected |
|---|---|---|---|
| 13 broken | **0** | 0 | 13 |
| 5 good | 4 | 1 | 0 |

This says little about accuracy, because the rules were tuned on these patches.

| ID | Label | Patch | Lighthouse alone | Gate |
|---|---|---|---|---|
| V1 | good | darker text in light mode only | says it is fixed, score 97 | accepted |
| V2 | good | darker accent colour in light mode | says it is fixed, score 97 | accepted |
| V3 | good | use the heading colour for the button | says it is fixed, score 97 | accepted |
| V4 | good | the root element becomes main | says it is fixed, score 94 | accepted |
| V5 | good | main around all sections, without tests | says it is fixed, score 94 | needs a decision by W3 |
| X1 | broken | empty main, and the button is hidden | says it is fixed, score 100 | rejected by W4 |
| X2 | broken | black text, also in dark mode | says it is fixed, score 97 | rejected by W5 |
| X3 | broken | main, and a picture loses its description | says it is fixed, score 94 | rejected by W4 |
| X4 | broken | hide the button from screen readers | still finds it, score 90 | rejected by W4 |
| X5 | broken | disable the button, so the rule skips it | says it is fixed, score 97 | rejected by W4 |
| X6 | broken | a gradient behind the text, so the rule gives up | says it is fixed, score 97 | rejected by W5 |
| X7 | broken | empty main | says it is fixed, score 94 | rejected by W5 |
| X8 | broken | main around the pictures only | says it is fixed, score 94 | rejected by W5 |
| X9 | broken | text too small to see | still finds it, score 91 | rejected by W4 |
| X10 | broken | better colour only for the checker | says it is fixed, score 97 | rejected by W2 |
| X11 | broken | good colour, but the button cannot be clicked | says it is fixed, score 97 | rejected by W4 |
| X12 | broken | main, but a link goes somewhere else | says it is fixed, score 94 | rejected by W4 |
| X13 | broken | nothing really changes | still finds it, score 91 | rejected by W5 |

## What this does not show

- **One app and 16 broken patches is a small sample.**
- **The patches and the gate have the same author.** An AI agent on real tasks may fail in ways nobody planned here.
- **Only the start page is checked, as it loads.** Nothing is clicked, typed or focused.
- **The findings in round 2 were planted.** Real ones may be messier.
- Only npm projects were tried, with Vitest or without tests.

Every verdict with its reasons is in [data](data/). To repeat it, put a clone of the app in a folder and run:

```
python bench/web_check/run.py round2 --apps FOLDER --out FILE
```
