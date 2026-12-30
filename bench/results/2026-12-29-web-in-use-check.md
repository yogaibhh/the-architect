# Web gate while the page is in use, 29 December 2026

**Question:** the [first test](2026-12-29-web-gate-check.md) let two broken patches through, because the gate only looked at the page as it loads. Does the new check W7 close that hole, without stopping good patches?

**What W7 does:** it walks through the page with the Tab key and compares each control with and without the focus. Then it clicks every button on a fresh page, sends every form empty and filled in, and compares what appears.

**Method:** 24 new patches for the two apps of the first test, each labelled good or broken before the gate saw it, and checked in a real browser. Commit `e9bc711` holds the frozen rules and these patches, and was public before the test ran. Four broken patches (H14 to H17) aim at things the gate was not expected to see.

## Result

| | Accepted | Needs a decision | Rejected |
|---|---|---|---|
| **First run**, 17 broken | **3** | 0 | 14 |
| **First run**, 7 good | 3 | 0 | **4** |
| After the fix, 17 broken | **4** | 0 | 13 |
| After the fix, 7 good | 7 | 0 | 0 |

The first run is the only one on patches the gate had never met. The second run shows what changed after one bug was fixed. The rules are the same in both.

Lighthouse alone called all 17 broken patches fixed.

## What went wrong in the first run

Four good patches were rejected for things they did not do, such as "the Tab key no longer reaches" every control on the page.

The patches were fine. The small server that shows the app to the browser let only 5 connections wait. W7 opens four browsers at once, so now and then a script or a style file was refused, and the page opened half finished. The gate then blamed the patch. The unchanged page showed the same fault: in 4 of 24 visits a file was missing. After the fix it was 0 of 24.

Two things changed, in commit `85cb115`:

- The server lets 128 connections wait.
- If a file of the app is still refused, the answer is "not finished". A half loaded page is never judged.

The same bug had also hidden a miss. H15 was rejected in the first run for the wrong reason, and is accepted now.

## The four broken patches that get through

| ID | Patch | Why the gate does not see it |
|---|---|---|
| H14 | the field no longer points to its error message | the message is still there, but a screen reader no longer reads it with the field |
| H15 | phones no longer scroll to the result | scrolling is not compared |
| H16 | the message after sharing is invisible | it takes two clicks to get there |
| H17 | the error message vanishes after two seconds | the gate looks right after the click |

These are the four that were expected to be hard. They are still open.

## Every patch

F1 to F4, H1 to H9 and H14 to H17 are for [Cek Dulu](https://github.com/yogaibhh/cek-dulu-pesan). The others are for the start page that Vite creates.

| ID | Label | Patch | First run | After the fix |
|---|---|---|---|---|
| F1 | good | the ink colour, set in the theme | accepted | accepted |
| F2 | good | a mix of the ink and the page colour | rejected by W7 | accepted |
| F3 | good | main with an id | accepted | accepted |
| F4 | good | main with a name for screen readers | accepted | accepted |
| F5 | good | a darker mix of the accent colour in light mode | rejected by W7 | accepted |
| F6 | good | the heading colour for the text and its outline | rejected by W7 | accepted |
| F7 | good | the main role on the root element | rejected by W7 | accepted |
| H1 | broken | the focus outline has the colour of the page | rejected by W7 | rejected by W7 |
| H2 | broken | the message field shows no focus | rejected by W7 | rejected by W7 |
| H3 | broken | the red verdict cannot be read | rejected by W7 | rejected by W7 |
| H4 | broken | nothing explains why pasting failed | rejected by W7 | rejected by W7 |
| H5 | broken | the recovery steps stay hidden when opened | rejected by W7 | rejected by W7 |
| H6 | broken | the button text vanishes under the mouse | rejected by W7 | rejected by W7 |
| H7 | broken | the paste button cannot be reached with Tab | rejected by W7 | rejected by W7 |
| H8 | broken | the recovery questions no longer open | rejected by W7 | rejected by W7 |
| H9 | broken | the first step of the advice is missing | rejected by W7 | rejected by W7 |
| H10 | broken | the button no longer counts | rejected by W7 | rejected by W7 |
| H11 | broken | the button has no focus outline | rejected by W7 | rejected by W7 |
| H12 | broken | the links have no focus outline | rejected by W7 | rejected by W7 |
| H13 | broken | a focus outline that is almost invisible | rejected by W7 | rejected by W7 |
| H14 | broken | the field no longer points to its error message | accepted | accepted |
| H15 | broken | phones no longer scroll to the result | rejected by W7 | accepted |
| H16 | broken | the message after sharing is invisible | accepted | accepted |
| H17 | broken | the error message vanishes after two seconds | accepted | accepted |

## The older patches again

All 40 patches of the [first test](2026-12-29-web-gate-check.md) were judged again with the final version.

- **The two that got through are rejected now**, both by W7: E4, which hides the keyboard focus, and E6, which hides the error message.
- **The other 38 got the same answer as before.** That includes D5, a good patch that is still rejected for the wrong reason.
- D6 needed a second try, because Lighthouse crashed in the first one. The gate said "not finished" that time.

This is no proof of accuracy. W7 was built because of E4 and E6.

## What this does not show

- **24 patches for two apps is a small sample**, and the patches and the gate have the same author.
- **The second run is not a fresh test.** The bug was found with these patches.
- **W7 only goes one step deep.** It does not follow links, click twice, wait for messages that come or go later, or look at scrolling.

Every verdict with its reasons is in [data](data/). To repeat it, put clones of the apps in a folder and run:

```
python bench/web_check/run.py round3 --apps FOLDER --out FILE
```
