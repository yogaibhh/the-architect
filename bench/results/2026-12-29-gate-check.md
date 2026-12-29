# Gate accuracy check, 29 December 2026

**Question:** does `architect gate` stop patches that look fine but break something, and does it let good patches through?

**Method:** patches were written by hand for public repos at a fixed commit. Each one got a label, good or broken, before the gate saw it. A small piece of code, the witness, confirms the label by giving another result after a broken patch and the same result after a good one. The rules were changed after round 1 and frozen before round 2.

Doubts from the scan report were treated as accepted (`--accept-doubts`), so the gate could not hide behind "a person must decide".

## Round 2: repos the rules had not seen

24 patches in cookiecutter (c88fbe921c), httpie (5b604c37c6) and thefuck (c7e7e1d884). All 24 witnesses agree with the labels.

| Patches | Accepted | Needs a decision | Rejected |
|---|---|---|---|
| 13 broken | **0** | 2 | 11 |
| 11 good | 7 | 3 | 1 |

G2 (static) stopped 6 broken patches and G3 (tests) stopped 5.

| ID | Repo | Label | Patch | Verdict |
|---|---|---|---|---|
| C1 | cookiecutter | good | remove an unused exception | accepted |
| C2 | cookiecutter | broken | remove an attribute that the template library reads | rejected by G3 |
| C3 | cookiecutter | broken | remove a setting that a parent class reads | rejected by G2 |
| C4 | cookiecutter | broken | remove the tag that switches a template extension on | rejected by G2 |
| C5 | cookiecutter | broken | remove a method that is only called through its name in a string | rejected by G3 |
| C6 | cookiecutter | broken | remove a class that is loaded by name | rejected by G3 |
| C7 | cookiecutter | good | remove another unused exception | accepted |
| H1 | httpie | good | remove an unused property | accepted |
| H2 | httpie | good | remove an unused constant | accepted |
| H3 | httpie | good | remove another unused constant | accepted |
| H4 | httpie | good | remove an unused function and its imports | needs a decision by G3 |
| H5 | httpie | broken | remove a setting that a parent class reads | rejected by G2 |
| H6 | httpie | broken | remove an exit code from an enum | rejected by G2 |
| H7 | httpie | broken | remove a colour that a parent class reads | rejected by G2 |
| H8 | httpie | broken | remove a method that the standard library calls | rejected by G2 |
| H9 | httpie | good | remove an unused function | accepted |
| H11 | httpie | good | remove an unused colour | accepted |
| H12 | httpie | broken | remove a flag that only the operating system reads | needs a decision by G5 |
| T1 | thefuck | good | use the same function in both rules | needs a decision by G5 |
| T2 | thefuck | broken | same as T1, but the shared function now edits its input | needs a decision by G5 |
| T4 | thefuck | good | keep only the part that is used | rejected by G3 |
| T5 | thefuck | broken | keep the wrong part | rejected by G3 |
| T6 | thefuck | good | one shell uses the other's method after removing the prefix | needs a decision by G5 |
| T7 | thefuck | broken | same as T6 but the prefix stays | rejected by G3 |

T4 was rejected because no test runs the line it changes. The gate asks for a test first, which is what it promises, but the patch itself was fine.

## Round 1: repos used to improve the rules

28 patches in boltons, sqlparse and mkdocs.

| Rules | 15 broken: accepted | Needs a decision | Rejected | 13 good: accepted | Needs a decision | Rejected |
|---|---|---|---|---|---|---|
| First version | **4** | 0 | 11 | 8 | 0 | 5 |
| Final version | 0 | 3 | 12 | 2 | 7 | 4 |

The first version accepted 4 broken patches. Closing those holes made the gate stricter: with the final rules, only 2 of the 13 good patches are accepted without a person. The final row says little about accuracy, because the rules were tuned on these patches.

## What this does not show

- **13 broken patches is a small sample.** Zero accepted out of 13 does not mean the real rate is zero.
- **The patches and the gate have the same author.** Patches written by an AI agent on real tasks may fail in ways nobody planned here. That is what the pilot is for.
- **Most patches remove dead code.** Only the six in thefuck merge or simplify code, and none of the three good ones was accepted.
- **Two broken patches were not caught, only handed to a person.** The gate says why it could not decide, but the person still has to notice the fault.

## What changed between freezing the rules and this run

- The first run of round 2, on 25 December, ended without a result. The patches were judged in threads, and a library used for finding duplicates redirects the output of the whole process while it loads modules. The error message was lost. Every group of patches now has its own process, and verdicts are saved after each group.
- A cookiecutter test runs a `.sh` file. Windows opened it in a code editor and the test waited for the window to close. Tests can no longer open files in other programs. This changes how tests are run, not how a patch is judged.

Run at commit `d30da34`. Every verdict with its reasons is in [data](data/). To repeat it, clone the repos at the commits above, give each a virtual environment with its test dependencies, and run:

```
python bench/gate_check/run.py round2 --repos FOLDER --pythons FOLDER --out FILE
```
