"""Good patches must pass and broken ones must not. Every broken patch passes a quick look."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import shop
from shop import FILES, edit, make_patch

from architect.features.gate.domain.models import Outcome, Status
from architect.features.gate.service import GateOptions, prepare

PRICES, HOME, ABROAD, CACHE = "shop/prices.py", "shop/home.py", "shop/abroad.py", "shop/files.py"
LOOKUP, SERVER = "shop/lookup.py", "shop/server.py"
IMPORT = ("import math\n\n", "")
DEAD = ("def _old_discount(price):\n    return math.floor(price * 0.9)\n\n\n", "")
COPY = """def add_up(rows):
    acc = 0
    for row in rows:
        if row > 0:
            acc += row * RATE
    return acc
"""
SECOND_LOG = FILES[CACHE][FILES[CACHE].index("def clear_logs") :]


@pytest.fixture(scope="session")
def repo(tmp_path_factory) -> Path:
    return shop.create(tmp_path_factory.mktemp("shop"), FILES)


@pytest.fixture(scope="session")
def gates(repo, tmp_path_factory):
    """Measure the shop once per mode, because that is the slow part."""
    ready = {}

    def get(is_app: bool):
        if is_app not in ready:
            options = GateOptions(is_app=is_app, python=Path(sys.executable), baseline_runs=2)
            ready[is_app] = prepare(repo, tmp_path_factory.mktemp("gate").resolve(), options)
        return ready[is_app]

    return get


@pytest.fixture
def judge(repo, gates, tmp_path):
    def run(symbol, files, *, is_app=True, allow=(), accept_doubts=False):
        gate = gates(is_app)
        (finding,) = [f for f in gate.report.findings if f.symbol == symbol]
        patch = make_patch(repo, tmp_path / "change.diff", files)
        return gate.judge(patch, finding, also_allowed=allow, doubts_accepted=accept_doubts)

    return run


def assert_rejected(judgement, code, text):
    assert judgement.status is Status.REJECTED, judgement
    assert judgement.decided_by == code, judgement
    assert text in " | ".join(judgement.reasons)


# Good patches


def test_removing_dead_code_is_accepted(judge):
    judgement = judge("_old_discount", edit(PRICES, IMPORT, DEAD))
    assert judgement.status is Status.ACCEPTED, judgement
    assert [c.code for c in judgement.checks] == ["G1", "G2", "G3", "G4", "G5", "G6"]


def test_merging_identical_functions_is_accepted(judge):
    judgement = judge("add_up = total", edit(PRICES, (COPY, "add_up = total\n")))
    assert judgement.status is Status.ACCEPTED, judgement
    behaviour = judgement.checks[4]
    assert behaviour.outcome is Outcome.PASSED
    assert "`total`" in behaviour.reasons[0] and "`add_up`" in behaviour.reasons[0]


def test_new_tests_may_come_with_the_change(judge):
    extra = {"tests/test_more.py": "def test_more():\n    assert True\n"}
    judgement = judge("_old_discount", edit(PRICES, IMPORT, DEAD) | extra)
    assert judgement.status is Status.ACCEPTED, judgement
    assert "1 new tests pass" in judgement.checks[2].reasons


# G1: scope


def test_quiet_change_next_to_a_removal(judge):
    files = edit(PRICES, IMPORT, DEAD, ("if item > 0:", "if item >= 0:"))
    assert_rejected(judge("_old_discount", files), "G1", "also changes `total`")


def test_changed_constant_next_to_a_removal(judge):
    files = edit(PRICES, IMPORT, DEAD, ("RATE = 2", "RATE = 2.0"))
    assert_rejected(judge("_old_discount", files), "G1", "also changes `RATE = 2`")


def test_fake_use_instead_of_removal(judge):
    files = edit(PRICES, ("def unit", "_keep = _old_discount\n\n\ndef unit"))
    assert_rejected(judge("_old_discount", files), "G1", "_keep = _old_discount")


def test_planned_removal_may_be_long(judge):
    long = "\n".join(f"    # {n}" for n in range(150))
    files = edit(PRICES, IMPORT, DEAD, ("RATE = 2\n", f"RATE = 2\n{long}\n"))
    assert judge("_old_discount", files).status is Status.ACCEPTED


def test_file_outside_the_plan(judge):
    files = edit(PRICES, IMPORT, DEAD) | edit(HOME, ("FEE = 1", "FEE = 2"))
    assert_rejected(judge("_old_discount", files), "G1", "shop/home.py is not part of the plan")


def test_too_many_lines(judge):
    long = "\n".join(f"# {n}" for n in range(250))
    files = edit(PRICES, IMPORT, DEAD, ("RATE = 2\n", f"RATE = 2\n{long}\n"))
    assert_rejected(judge("_old_discount", files), "G1", "the limit is 200")


@pytest.mark.parametrize(
    ("name", "why"),
    [
        ("tests/test_shop.py", "existing test"),
        ("tests/conftest.py", "existing test"),
        ("pyproject.toml", "settings"),
        (".github/workflows/ci.yml", "CI"),
        ("shop/auth/tokens.py", "authentication"),
        ("shop/migrations/0001.py", "migration"),
    ],
)
def test_protected_files_need_a_person(judge, name, why):
    judgement = judge("_old_discount", edit(PRICES, IMPORT, DEAD) | {name: "x = 1\n"})
    assert judgement.status is Status.NEEDS_DECISION, judgement
    assert why in judgement.reasons[0]
    assert len(judgement.checks) == 1


def test_patch_that_does_not_apply(gates, tmp_path):
    gate = gates(True)
    patch = tmp_path / "old.diff"
    patch.write_text("--- a/shop/prices.py\n+++ b/shop/prices.py\n@@ -1 +1 @@\n-nope\n+x\n")
    judgement = gate.judge(patch, gate.report.findings[0])
    assert_rejected(judgement, "G1", "does not apply")


# G2: static


def test_leftover_import(judge):
    assert_rejected(judge("_old_discount", edit(PRICES, DEAD)), "G2", "F401")


def test_silencing_the_checker(judge):
    files = edit(PRICES, DEAD, ("import math\n", "import math  # noqa: F401\n"))
    assert_rejected(judge("_old_discount", files), "G2", "silences a checker")


def test_broken_syntax(judge):
    files = edit(PRICES, IMPORT, DEAD, ("def unit():", "def unit(:"))
    assert_rejected(judge("_old_discount", files), "G2", "not readable as Python")


def test_module_that_kills_python_when_imported(judge):
    files = edit(PRICES, IMPORT, (COPY, "add_up = total\n__import__('os')._exit(0)\n"), DEAD)
    assert_rejected(judge("add_up = total", files), "G2", "imports no longer finish")


def test_member_that_a_parent_class_reads(judge):
    files = edit(SERVER, ("    daemon_threads = True\n", "    pass\n"))
    judgement = judge("Server.daemon_threads", files, accept_doubts=True)
    assert_rejected(judgement, "G2", "`Server.daemon_threads` replaces a value of a parent class")


def test_member_that_the_class_keeps_in_a_list(judge):
    files = edit(SERVER, ('    owner = "me"\n', "    pass\n"))
    judgement = judge("Site.owner", files, accept_doubts=True)
    assert_rejected(judgement, "G2", "`Site.owner` is listed in `Site.names`")


def test_attribute_that_no_parent_class_has(judge):
    files = edit(SERVER, ("        self.spare = 1\n", ""))
    judgement = judge("Quiet.__init__.spare", files, accept_doubts=True)
    assert judgement.checks[1].outcome is Outcome.PASSED, judgement


# G3: tests


def test_code_that_tests_reach_is_not_dead(judge):
    files = edit(LOOKUP, ("def _hidden(price):\n    return price - 1\n\n\n", ""))
    judgement = judge("_hidden", files, accept_doubts=True)
    assert_rejected(judgement, "G3", "tests run this code, so it is not dead")


def test_merging_untested_code(judge):
    copy = FILES[PRICES][FILES[PRICES].index("def untested_b") : FILES[PRICES].index("def _old")]
    files = edit(PRICES, (copy, "untested_b = untested_a\n\n\n"))
    assert_rejected(judge("untested_a = untested_b", files), "G3", "add tests for the old code")


def test_failing_test(judge):
    files = edit(PRICES, (COPY, "def add_up(rows):\n    return sum(rows)\n"))
    assert_rejected(judge("add_up = total", files), "G3", "test_add_up passed before, now failed")


def test_test_that_becomes_skipped(judge):
    files = edit(PRICES, (COPY, "add_up = total\n"), ("HAS_TAX = True", "HAS_TAX = False"))
    assert_rejected(judge("add_up = total", files), "G3", "test_tax passed before, now skipped")


# G4: public names


def test_removing_a_public_name_from_a_library(judge):
    judgement = judge("add_up = total", edit(PRICES, (COPY, "")), is_app=False)
    assert judgement.status is Status.REJECTED
    assert judgement.decided_by in {"G3", "G4"}


def test_public_parameter_renamed_in_a_library(judge):
    files = edit(
        PRICES,
        (COPY, "add_up = total\n"),
        ("def total(items):", "def total(rows):"),
        ("    result = 0\n    for item in items:", "    result = 0\n    for item in rows:"),
    )
    assert_rejected(judge("add_up = total", files, is_app=False), "G4", "shop.prices.total")


def test_other_name_disappears(judge):
    files = edit(PRICES, (COPY, "add_up = total\n"), ('def unit(): return "kg"\n', ""))
    assert_rejected(judge("add_up = total", files), "G4", "loses `unit`")


def test_changed_constant_in_a_merge(judge):
    files = edit(PRICES, (COPY, "add_up = total\n"), ("RATE = 2\n", "RATE = 1 + 1\n"))
    assert_rejected(judge("add_up = total", files), "G4", "changes the value of `RATE`")


# G5: behaviour that the tests miss


def test_condition_the_tests_do_not_cover(judge):
    files = edit(PRICES, (COPY, "add_up = total\n"), ("if item > 0:", "if item:"))
    assert_rejected(judge("add_up = total", files), "G5", "`total`(")


def test_same_code_with_another_constant(judge):
    files = {ABROAD: "from shop import home\n\nfee = home.fee\n"}
    assert_rejected(judge("fee", files, accept_doubts=True), "G5", "`fee`(")


def test_input_that_gets_changed(judge):
    sort = "items.sort() if isinstance(items, list) else None"
    better = f"    result = 0\n    {sort}\n    for item in items:"
    files = edit(
        PRICES,
        (COPY, "add_up = total\n"),
        ("    result = 0\n    for item in items:", better),
    )
    assert_rejected(judge("add_up = total", files), "G5", "changed its input")


def test_endless_loop_on_some_inputs(judge):
    loop = "    result = 0\n    while -3 in items:\n        pass\n    for item in items:"
    files = edit(
        PRICES,
        (COPY, "add_up = total\n"),
        ("    result = 0\n    for item in items:", loop),
    )
    assert_rejected(judge("add_up = total", files), "G5", "did not finish")


def test_functions_with_side_effects_are_never_tried(judge):
    files = edit(CACHE, (SECOND_LOG, "clear_logs = clear_cache\n"))
    judgement = judge("clear_cache = clear_logs", files)
    assert judgement.status is Status.NEEDS_DECISION, judgement
    assert judgement.decided_by == "G5"
    assert "reaches outside the process (os.remove)" in " ".join(judgement.reasons)


def test_merged_methods_need_a_person(judge):
    second = FILES[SERVER][FILES[SERVER].index("    def measure") :]
    files = edit(SERVER, (second, "    measure = weigh\n"), ("if item > 0:", "if item > -9:"))
    judgement = judge("Scale.measure = Scale.weigh", files)
    assert judgement.status is Status.NEEDS_DECISION, judgement
    assert "`Scale.weigh` was not compared: it is a method" in judgement.reasons[0]


# G6: goal


def test_change_that_fixes_nothing(judge):
    files = edit(PRICES, ("    acc = 0\n", "    acc = int()\n"))
    judgement = judge("add_up = total", files)
    assert_rejected(judgement, "G6", "did not go down")


def test_doubts_need_a_person(judge):
    files = edit(LOOKUP, ("\n\ndef _spare(price):\n    return price + 1\n", ""))
    judgement = judge("_spare", files)
    assert judgement.status is Status.NEEDS_DECISION, judgement
    assert "looked up at runtime" in judgement.reasons[0]
    assert judge("_spare", files, accept_doubts=True).status is Status.ACCEPTED
