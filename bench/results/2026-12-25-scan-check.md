# Scan accuracy check, 25 December 2026

**Question:** when `architect scan` calls something a candidate, how often is it wrong?

**Method:** scan public repos at a fixed commit, then look up every candidate by hand with a whole-word search over all tracked files. Rules were changed after round 1 and frozen before round 2. Applications were scanned with `--app`.

## Round 1: repos used to improve the rules

| Repo | Commit | Mode | Candidates | Wrong |
|---|---|---|---|---|
| boltons | d31d821d56 | library | 2 | 0 |
| pipx | 0804e40807 | app | 2 | 2 |
| thefuck | c7e7e1d884 | app | 1 (duplicate) | 0 |
| httpie | 5b604c37c6 | app | 6 | 1 |
| **Total** | | | **11** | **3 (27%)** |

sqlparse and humanize were scanned too and had no candidates.

What was wrong, and the rule it led to:

| Candidate | Why it is not dead | New rule |
|---|---|---|
| pipx `__getattr__` | Python calls it when a module attribute is missing | Skip module-level double-underscore functions |
| pipx `_CustomBuildHook` | Hatch finds it through its base class | A class whose base comes from elsewhere needs review |
| httpie `Document` import | Used in a type hint written as a string | Names inside strings also protect imports |

An earlier prototype also listed 21 function parameters in boltons as candidates. Removing a parameter changes how a function is called, so parameters are now never candidates.

With the final rules the same four repos give 8 candidates and none of the 3 mistakes. That number says little, because the rules were tuned on these repos.

## Round 2: repos the rules had not seen

| Repo | Commit | Source lines | Candidates | Right | Debatable | Wrong |
|---|---|---|---|---|---|---|
| mkdocs | 2862536793 | 7,116 | 1 | 1 | 0 | 0 |
| cookiecutter | c88fbe921c | 2,812 | 2 | 0 | 2 | 0 |
| beets | c7422d1933 | 51,361 | 4 | 4 | 0 | 0 |
| **Total** | | | **7** | **5** | **2** | **0** |

"Right" means the name appears exactly once in the repo, at its own definition. The two debatable ones are exception classes in cookiecutter. Nothing in the repo uses them, but the authors left the comment `# unused locally`, so they may be kept for outside users.

In the same three repos, 408 more dead code findings were marked "needs review". In a random sample of 20, several are clearly in use, for example `Server.cmd_decoders` in beets, which is called through a name built at runtime.

## What this does not show

- **Seven candidates is a small sample.** Zero wrong out of seven does not mean the error rate is zero.
- **Missed dead code was not measured.** One known cause: the first proof goes by name, so a dead `lines` property stays hidden when any other `lines` exists. This happened in The Architect's own code.
- **"Needs review" is broad.** Some of those 408 are probably dead. The scan prefers doubt over a wrong candidate.
- **Duplicates got a light check.** The one duplicate candidate (thefuck, two identical `get_new_command` functions) and the copied `OrderedMultiDict` class in boltons were confirmed with a diff. The other duplicate findings were not checked one by one.
- **Nothing was deleted.** Whether tests still pass after removal is the job of the gate in stage 2.

## Read-only check

`git status --porcelain --ignored` was empty in all nine repos after scanning.
