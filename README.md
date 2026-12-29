# The Architect

AI proposes refactors to Python code. Measurements decide what is kept.

**Status:** stage 2 of 6. `scan` finds problems and `gate` judges a patch. No AI is connected yet, and neither command changes your code. The full plan is in [SPEC.md](SPEC.md) (Indonesian).

## Try it

Needs Git and [uv](https://docs.astral.sh/uv/).

```
uv run architect scan path/to/repo --out path/to/report
```

Add `--app` when the repo is an application and nothing outside it uses its public names. Without it, every public name is treated as possibly used by someone else.

The report comes as `report.md` for people and `report.json` for the next stages.

## What scan looks for

| Check | How | Can become an automatic edit later |
|---|---|---|
| Dead code | Nothing refers to the name, and nothing suggests hidden use | Yes |
| Duplicates | Same structure after renaming local variables | Yes |
| Complexity | More than 10 independent paths (ruff) | No |
| Security | Known risky patterns (bandit) | No |

Every dead code and duplicate finding gets a verdict:

- **Candidate:** all proofs agree and no doubt was found.
- **Needs review:** at least one reason to believe the code matters, and the report says which. Examples: a decorator, a name inside a string, `getattr` with a computed name, a base class from another package, or two copies that use the same name for different things.

If a check crashes or a file cannot be read, the report lists it under "Not checked". It never counts as a clean result.

## How accurate is scan

On three applications the rules had not seen before, 5 of 7 dead code candidates were right, none were wrong, and 2 are debatable. That is a small sample. See [the full check](bench/results/2026-12-25-scan-check.md), including what the first version got wrong.

## Judge a patch

```
uv run architect gate path/to/repo --patch change.diff --finding ID --app
```

The ID comes from the scan report. The repo needs a clean Git state, tests that run on Python 3.12 or newer, and a `.venv`. Use `--python` if its dependencies live elsewhere.

The gate copies the repo twice, applies the patch to one copy, and compares them:

| Check | Rejects a patch that |
|---|---|
| G1 Scope | touches files outside the plan, is too large, or changes more than the dead code it removes |
| G2 Static | breaks an import, adds a lint error, silences a checker, or removes a class member that is used behind the scenes |
| G3 Tests | makes a test fail, vanish or get skipped, or merges code that the tests barely run |
| G4 Public names | loses a name that is still needed, or changes the public API of a library |
| G5 Behaviour | makes a function return something else for up to 200 invented inputs |
| G6 Goal | does not remove the finding, does not shrink the code, or creates a new duplicate |

There are four possible answers: **accepted**, **rejected**, **needs a decision** and **not finished**. Anything the gate cannot prove needs a decision. It is never counted as passed.

## How accurate is the gate

24 hand-made patches for three projects the rules had not seen before:

| Patches | Accepted | Needs a decision | Rejected |
|---|---|---|---|
| 13 broken | **0** | 2 | 11 |
| 11 good | 7 | 3 | 1 |

That is a small sample, and the patches and the gate have the same author. See [the full check](bench/results/2026-12-29-gate-check.md), including the four broken patches that the first version accepted.

## Safety

Scan parses files as text. It does not import or run the scanned code, does not load the repo's tool settings, and refuses to write its report inside the repo.

Gate runs the tests of the repo, which means running its code. It uses temporary copies without your `.env` files, tokens or home folder settings, blocks network connections from the tests, and stops everything after a time limit. This is a fence, not a sandbox: the code can still read files on your computer, and programs started by a test are not watched. Only use it on repos you trust.

## Development

```
uv run pytest
uv run ruff check src tests
```
