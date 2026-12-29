"""The small decisions inside the gate, without running any repo."""

from __future__ import annotations

import ast

import pytest

from architect.core.verdict import Outcome
from architect.features.gate.domain.behaviour import compare
from architect.features.gate.domain.inputs import Unknown, make_inputs
from architect.features.gate.domain.models import Baseline, TestRun
from architect.features.gate.domain.structure import difference_outside, is_pure_removal, size_of
from architect.features.gate.domain.tests import compare_tests, function_lines
from architect.features.scan.domain.models import Location


def function(code: str) -> ast.FunctionDef:
    return ast.parse(code).body[0]


def arguments(code: str, calls=()) -> list[tuple]:
    return [ast.literal_eval(text) for text in make_inputs(function(code), list(calls), 100)]


def test_inputs_follow_type_hints():
    found = arguments("def f(a: int, b: list[str], *, c: bool = False): ...")
    assert len(found) > 50
    for args, kwargs in found:
        assert type(args[0]) is int
        assert all(type(item) is str for item in args[1])
        assert set(kwargs) <= {"c"}
    assert {bool(kwargs) for _, kwargs in found} == {True, False}


def test_inputs_follow_recorded_calls():
    calls = [[["str", "fast"], ["int", 3]], [["str", "slow"], ["NoneType"]]]
    found = arguments("def f(mode, size): ...", calls)
    assert {"fast", "slow"} <= {args[0] for args, _ in found}
    assert {type(args[1]) for args, _ in found} == {int, type(None)}


def test_optional_parameters_are_sometimes_left_out():
    found = arguments("def f(a: int, b: int = 2): ...")
    assert {len(args) for args, _ in found} == {1, 2}


def test_parameter_with_unknown_type():
    with pytest.raises(Unknown, match="nothing is known about parameter `a`"):
        arguments("def f(a): ...")
    with pytest.raises(Unknown, match=r"takes a shop\.Cart object"):
        arguments("def f(a): ...", [[["object", "shop.Cart"]]])
    assert {len(args) for args, _ in arguments("def f(a: int, b=None): ...")} == {1}


INPUT = "((1,), {})"


@pytest.mark.parametrize(
    ("old", "again", "new", "differs"),
    [
        ("returned 1", "returned 1", "returned 1", False),
        ("returned 1", "returned 1", "returned 2", True),
        ("returned 1", "returned 1", "raised KeyError", True),
        ("raised KeyError", "raised KeyError", "raised ValueError", True),
        ("raised TypeError", "raised TypeError", "raised AttributeError", False),
        ("returned 0.3", "returned 0.7", "returned 0.1", False),
    ],
)
def test_what_counts_as_a_difference(old, again, new, differs):
    assert bool(compare([old], [again], [new], [INPUT]).difference) is differs


def test_random_results_do_not_count_as_evidence():
    assert compare(["returned 1"], ["returned 2"], ["returned 1"], [INPUT]).useful == 0


def outcomes(**changes) -> TestRun:
    return TestRun({"a[x]": "passed", "a[y]": "passed", "b": "passed", "c": "failed"} | changes)


def after(run: TestRun, *gone: str):
    base = Baseline(outcomes().outcomes, (), {}, {})
    return compare_tests(base, TestRun({k: v for k, v in run.outcomes.items() if k not in gone}))


def test_comparing_test_runs():
    assert after(outcomes()).outcome is Outcome.PASSED
    assert after(outcomes(b="skipped")).reasons == ("b passed before, now skipped",)
    assert after(outcomes(), "b").reasons == ("b passed before, now missing",)
    assert after(outcomes(new="failed")).reasons == ("new test new: failed",)
    assert after(outcomes(c="passed")).outcome is Outcome.PASSED


def test_relabelled_case_is_not_lost():
    assert after(outcomes(**{"a[z]": "passed"}), "a[y]").outcome is Outcome.PASSED
    assert after(outcomes(**{"a[z]": "failed"}), "a[y]").outcome is Outcome.REJECTED
    assert after(outcomes(), "a[y]").outcome is Outcome.REJECTED


OLD = """
if TYPE:
    from x import Y

class A:
    def go(self):
        if self.ready:
            self.seen = 1
        else:
            print(1)
        return 2
"""


def test_pure_removal_inside_a_function():
    place = [Location("a.py", 8, 8)]
    old = ast.parse(OLD)
    clean = ast.parse(OLD.replace("self.seen = 1", "pass"))
    more = ast.parse(OLD.replace("self.seen = 1", "pass").replace("return 2", "return 3"))
    other = ast.parse(OLD.replace("self.seen = 1", "pass").replace("class A", "class B"))
    assert is_pure_removal(old, clean, place)
    assert not is_pure_removal(old, more, place)
    assert difference_outside(old, more, place) == ()
    assert difference_outside(old, other, place)


def test_size_ignores_comments_and_docstrings():
    assert size_of(ast.parse('def f():\n    """Text."""\n    # note\n    return 1\n')) == size_of(
        ast.parse("def f(): return 1")
    )


def test_function_lines_leave_out_module_level():
    assert function_lines("x = 1\n\ndef f():\n    y = 2\n    return y\n") == {4, 5}


def test_description_below_a_removed_name():
    old = 'class A:\n    x = 1\n    """About x."""\n    y = 2\n    """About y."""\n'
    place = [Location("a.py", 2, 2)]
    both = ast.parse('class A:\n    y = 2\n    """About y."""\n')
    wrong = ast.parse('class A:\n    x = 1\n    """About x."""\n    y = 2\n')
    assert difference_outside(ast.parse(old), both, place) == ()
    assert difference_outside(ast.parse(old), wrong, place)
