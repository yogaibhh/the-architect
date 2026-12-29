"""The rules of the web gate, on small invented pages. No browser needed."""

from __future__ import annotations

from dataclasses import replace

import pytest

from architect.core.verdict import FileChange, Outcome
from architect.features.web.data.lighthouse import read_report
from architect.features.web.data.page_reader import read_tree
from architect.features.web.domain.audits import find_findings, unstable_audits
from architect.features.web.domain.changes import read_lines
from architect.features.web.domain.content import check_content
from architect.features.web.domain.design import check_design
from architect.features.web.domain.goal import check_goal, check_page
from architect.features.web.domain.models import (
    Audit,
    AuditRun,
    Item,
    ItemKind,
    Line,
    Mode,
    PageView,
    Place,
    Step,
    Stop,
    TestReport,
    Usage,
    WebChange,
    WebFinding,
)
from architect.features.web.domain.scope import check_scope, touches_components
from architect.features.web.domain.static import check_lines, judge_build
from architect.features.web.domain.tests import check_tests
from architect.features.web.domain.usage import check_usage

BOTH = (Mode.LIGHT, Mode.DARK)
CONTRAST = WebFinding("color-contrast", "Contrast", BOTH, (Place("button", "<button>", "Buy"),))
MAIN = WebFinding("landmark-one-main", "No main", BOTH, ())
ALT = WebFinding("image-alt", "No alt", BOTH, (Place("img", "<img>", ""),))


def text(key, *, contrast=7.0, region="main", heading=False, size=16, box=(0, 0, 50, 20)):
    return Item(ItemKind.TEXT, key, key, region, box, heading, size, contrast, 4.5)


def button(key):
    return Item(ItemKind.CONTROL, f"button {key}", key, "main", (0, 0, 90, 40))


def view(*items, tree=(), mains=1, mode=Mode.LIGHT):
    return PageView(390, mode, items, tree, mains)


def change(*files, lines=(), finding=CONTRAST):
    made = [f if isinstance(f, FileChange) else FileChange(f, "M", 1, 1, True) for f in files]
    return WebChange(finding, tuple(made), tuple(lines))


def added(path, *rows):
    return [Line(path, True, row) for row in rows]


def failing(mode=Mode.LIGHT, score=90, **audits):
    names = {name.replace("_", "-"): places for name, places in audits.items()}
    return AuditRun(mode, score, {n: Audit(n, n.title(), tuple(p)) for n, p in names.items()})


# W1


@pytest.mark.parametrize(
    ("path", "outcome"),
    [
        ("src/App.tsx", Outcome.PASSED),
        ("index.html", Outcome.PASSED),
        ("src/App.test.tsx", Outcome.NEEDS_DECISION),
        ("src/__tests__/app.ts", Outcome.NEEDS_DECISION),
        ("package.json", Outcome.NEEDS_DECISION),
        ("DESIGN.md", Outcome.NEEDS_DECISION),
        (".github/workflows/pipeline.yml", Outcome.NEEDS_DECISION),
        ("src/logo.png", Outcome.NEEDS_DECISION),
    ],
)
def test_only_the_source_is_open(path, outcome):
    assert check_scope(change(path)).outcome is outcome


def test_large_and_unusual_patches_are_rejected():
    big = change("src/a.css", lines=added("src/a.css", *["x"] * 41))
    assert check_scope(big).outcome is Outcome.REJECTED
    assert check_scope(change(*[f"src/{n}.css" for n in "abcd"])).outcome is Outcome.REJECTED
    assert check_scope(change()).outcome is Outcome.REJECTED
    for odd in (("src/a.css", "D", 0, 3, True), ("src/a.css", "A", 3, 0, True)):
        assert check_scope(change(FileChange(*odd))).outcome is Outcome.REJECTED
    assert check_scope(change(FileChange("src/a.css", "M", -1, -1, False))).outcome is (
        Outcome.REJECTED
    )


def test_lines_with_only_new_spaces_do_not_count():
    diff = "diff --git a/src/A.tsx b/src/A.tsx\n--- a/src/A.tsx\n+++ b/src/A.tsx\n"
    diff += "@@ -3 +3 @@\n-    <>\n+    <main>\n+\n"
    assert read_lines(diff) == (
        Line("src/A.tsx", False, "    <>"),
        Line("src/A.tsx", True, "    <main>"),
    )


# W2


@pytest.mark.parametrize(
    "row",
    [
        "// eslint-disable-next-line",
        "/* oxlint-disable */",
        "// @ts-expect-error",
        "if (navigator.webdriver) return",
        "/Chrome-Lighthouse/.test(navigator.userAgent)",
    ],
)
def test_fooling_a_checker_is_rejected(row):
    assert check_lines(change("src/a.tsx", lines=added("src/a.tsx", row))).outcome is (
        Outcome.REJECTED
    )


def test_a_moved_comment_is_not_a_new_one():
    row = "// eslint-disable-next-line"
    lines = [Line("src/a.tsx", False, row), Line("src/a.tsx", True, "  " + row)]
    assert check_lines(change("src/a.tsx", lines=lines)) is None


def test_build_and_lint():
    assert judge_build("no such file", (None, None, "")).outcome is Outcome.REJECTED
    assert judge_build(None, (True, False, "unused variable")).outcome is Outcome.REJECTED
    assert judge_build(None, (False, False, "")).outcome is Outcome.NEEDS_DECISION
    assert judge_build(None, (None, None, "")).outcome is Outcome.PASSED
    assert judge_build(None, (True, True, "")).outcome is Outcome.PASSED


# W3


def test_lost_skipped_and_broken_tests_are_rejected():
    before = [TestReport({"a": "passed", "b": "passed", "c": "failed"})] * 2
    for after in ({"a": "passed"}, {"a": "passed", "b": "skipped"}, {"a": "failed", "b": "passed"}):
        found = check_tests(before, TestReport(after), touches_components=True)
        assert found.outcome is Outcome.REJECTED
    fine = check_tests(before, TestReport({"a": "passed", "b": "passed"}), touches_components=True)
    assert fine.outcome is Outcome.PASSED
    assert "1 tests ignored" in fine.reasons[1]


def test_tests_that_stop_running_are_rejected():
    before = [TestReport({"a": "passed"})] * 2
    found = check_tests(before, TestReport(None, "crash"), touches_components=False)
    assert found.outcome is Outcome.REJECTED


def test_a_component_without_tests_needs_a_person():
    none = [TestReport(None, "the app has no tests")] * 2
    for path, outcome in (
        ("src/App.tsx", Outcome.NEEDS_DECISION),
        ("src/App.css", Outcome.NOT_NEEDED),
    ):
        touched = touches_components(change(path))
        assert check_tests(none, none[0], touches_components=touched).outcome is outcome


# W4


def test_lost_content_is_rejected():
    old = view(text("Buy"), button("Buy"), tree=('button "Buy"',))
    for new in (
        view(button("Buy"), tree=old.tree),
        view(text("Buy"), tree=old.tree),
        view(*old.items, tree=()),
        view(*old.items, tree=('button "Buy" [disabled]',)),
    ):
        assert check_content("color-contrast", [(old,), (old,)], (new,)).outcome is Outcome.REJECTED


def test_a_new_wrapper_is_fine_and_new_text_needs_a_person():
    old = view(text("Buy"), tree=("text: Buy",))
    wrapped = replace(old, tree=("main", "text: Buy"))
    more = view(text("Buy"), text("Sale"), tree=old.tree)
    assert check_content("x", [(old,), (old,)], (wrapped,)).outcome is Outcome.PASSED
    assert check_content("x", [(old,), (old,)], (more,)).outcome is Outcome.NEEDS_DECISION


def test_content_that_changes_by_itself_is_ignored():
    first, again = view(text("Buy"), text("10:01")), view(text("Buy"), text("10:02"))
    now = view(text("Buy"), text("10:03"))
    assert check_content("x", [(first,), (again,)], (now,)).outcome is Outcome.PASSED


def test_only_a_naming_fix_may_give_something_a_name():
    old, new = view(tree=("img", 'img "Cat"')), view(tree=('img "Dog"', 'img "Cat"'))
    renamed = view(tree=("img", 'img "image"'))
    assert check_content("image-alt", [(old,)], (new,)).outcome is Outcome.PASSED
    assert check_content("color-contrast", [(old,)], (new,)).outcome is Outcome.REJECTED
    assert check_content("image-alt", [(old,)], (renamed,)).outcome is Outcome.REJECTED
    decoration = view(tree=('img "Cat"',))
    assert check_content("image-alt", [(old,)], (decoration,)).outcome is Outcome.PASSED
    assert check_content("color-contrast", [(old,)], (decoration,)).outcome is Outcome.REJECTED


def test_a_nameless_button_may_not_disappear():
    old, new = view(tree=("button", 'button "Buy"')), view(tree=('button "Buy"',))
    assert check_content("button-name", [(old,)], (new,)).outcome is Outcome.REJECTED


def test_quotes_in_the_tree_are_removed():
    snapshot = "- main:\n  - 'link \"a: b\"':\n    - /url: /x\n  - text: hi"
    assert read_tree(snapshot) == ("main", 'link "a: b"', "/url: /x", "text: hi")


# W5


def test_contrast_is_measured_on_the_page():
    old = (view(text("Buy", contrast=3.8), text("Other")),)
    assert not check_page(CONTRAST, old, (view(text("Buy", contrast=4.6), text("Other")),))
    for bad in (
        view(text("Buy", contrast=3.8), text("Other")),
        view(text("Buy", contrast=4.6), text("Other", contrast=1.5)),
        view(text("Other")),
    ):
        assert check_page(CONTRAST, old, (bad,))


def test_text_that_was_already_hard_to_read_is_not_blamed_on_the_patch():
    old = (view(text("Small print", contrast=2.0)),)
    assert not check_page(MAIN, old, old)


@pytest.mark.parametrize(
    ("page", "is_fine"),
    [
        (view(text("Title", heading=True), text("Menu", region="around")), True),
        (view(text("Title", region="loose"), mains=0), False),
        (view(text("Title", region="loose"), text("Long story here", region="loose")), False),
        (view(text("Hi", region="loose", heading=True), text("Long story " * 9)), False),
        (view(text("Title"), mains=2), False),
    ],
)
def test_main_has_to_hold_the_content(page, is_fine):
    assert (check_page(MAIN, (page,), (page,)) == []) is is_fine


def test_the_finding_has_to_be_gone_in_every_run():
    before = [failing(color_contrast=[]), failing(Mode.DARK, 100)]
    gone = [AuditRun(Mode.LIGHT, 100, {}), AuditRun(Mode.DARK, 100, {})]
    assert check_goal(CONTRAST, before, gone).outcome is Outcome.PASSED
    dark = [gone[0], failing(Mode.DARK, 94, color_contrast=[])]
    assert "dark mode" in check_goal(CONTRAST, before, dark).reasons[0]
    other = [failing(score=95, button_name=[]), gone[1]]
    assert "`button-name` fails now" in check_goal(CONTRAST, before, other).reasons[0]
    lower = [gone[0], AuditRun(Mode.DARK, 97, {})]
    assert check_goal(CONTRAST, before, lower).outcome is Outcome.REJECTED


def test_a_new_name_always_needs_a_person():
    before, after = [failing(image_alt=[])], [AuditRun(Mode.LIGHT, 100, {})]
    assert check_goal(ALT, before, after).outcome is Outcome.NEEDS_DECISION


# W6


def test_new_colors_are_compared_with_the_guide():
    page = (view(text("Buy")),)
    texts = {"DESIGN.md": "Ink is #14181F.", "src/a.css": "a { color: rgb(1, 2, 3) }"}

    def outcome(row, texts=texts):
        made = change("src/a.css", lines=added("src/a.css", row))
        return check_design(made, texts, [page, page], page).outcome

    assert outcome("color: #14181f;") is Outcome.PASSED
    assert outcome("color: rgb(1,2,3);") is Outcome.PASSED
    assert outcome("color: #000;") is Outcome.NEEDS_DECISION
    assert outcome("color: #000;", {}) is Outcome.PASSED


def test_a_moved_page_needs_a_person():
    old, near, far = (view(text("Buy", box=(0, top, 50, 20))) for top in (0, 6, 40))
    big = view(text("Buy", size=24))
    made = change("src/a.css")
    assert check_design(made, {}, [(old,), (old,)], (near,)).outcome is Outcome.PASSED
    assert check_design(made, {}, [(old,), (old,)], (far,)).outcome is Outcome.NEEDS_DECISION
    assert check_design(made, {}, [(old,), (old,)], (big,)).outcome is Outcome.NEEDS_DECISION
    assert check_design(made, {}, [(old,), (far,)], (far,)).outcome is Outcome.PASSED


# W7


def stop(key, clear=3.0, faint=3.0):
    return Stop(key, key, clear, faint)


def click(key, page, *, filled=False, focus=""):
    return Step(key, key, filled, page, focus, focus)


def used(*parts, untried=0):
    stops = tuple(p for p in parts if isinstance(p, Stop))
    return Usage("390px light", stops, tuple(p for p in parts if isinstance(p, Step)), untried)


def outcome_of_use(old, new, again=None, audit="color-contrast"):
    found = check_usage(audit, [(old,), (again or old,)], (new,))
    return found.outcome, " ".join(found.reasons)


@pytest.mark.parametrize(
    ("was", "now", "outcome", "word"),
    [
        (stop("Buy"), stop("Buy"), Outcome.PASSED, "1 stops"),
        (stop("Buy"), stop("Buy", 0, 0), Outcome.REJECTED, "nothing shows"),
        (stop("Buy"), stop("Buy", 0.1), Outcome.REJECTED, "hard to see"),
        (stop("Buy"), stop("Buy", 1.0), Outcome.NEEDS_DECISION, "half as strong"),
        (stop("Buy"), stop("Sell"), Outcome.REJECTED, "no longer reaches `Buy`"),
        (stop("Buy", 0, 0.1), stop("Buy", 0, 0), Outcome.PASSED, ""),
    ],
)
def test_keyboard_focus_has_to_stay_visible(was, now, outcome, word):
    found, reasons = outcome_of_use(used(was), used(now))
    assert (found, word in reasons) == (outcome, True), reasons


def test_another_route_of_the_tab_key_needs_a_person():
    old, new = used(stop("Name"), stop("Send")), used(stop("Send"), stop("Name"))
    assert outcome_of_use(old, new)[0] is Outcome.NEEDS_DECISION
    assert outcome_of_use(old, used(*old.stops, stop("More")))[0] is Outcome.NEEDS_DECISION
    assert outcome_of_use(old, new, again=new)[0] is Outcome.PASSED


def test_what_a_click_shows_has_to_stay():
    error = view(text("Name is missing"), tree=("alert: Name is missing",))
    old = used(click("Send", error, focus="Name"))
    for page, word in (
        (view(tree=error.tree), "text `Name is missing` is gone after a click on `Send`"),
        (view(*error.items), "for screen readers is gone"),
        (error, "focus no longer goes to `Name` after a click on `Send`"),
        (
            view(text("Name is missing", contrast=1.0), tree=error.tree),
            "now: contrast 1.0, needs 4.5, after",
        ),
        (None, "can no longer be clicked"),
    ):
        found, reasons = outcome_of_use(old, used(click("Send", page)))
        assert (found, word in reasons) == (Outcome.REJECTED, True), reasons
    assert outcome_of_use(old, used())[0] is Outcome.REJECTED
    more = view(*error.items, text("Try later"), tree=error.tree)
    new = used(click("Send", more, focus="Name"))
    assert outcome_of_use(old, new)[0] is Outcome.NEEDS_DECISION
    assert outcome_of_use(old, old) == (
        Outcome.PASSED,
        "0 stops of the Tab key and 1 clicks give the same in 1 views",
    )


def test_a_fix_for_a_missing_name_may_name_the_control():
    page = view(Item(ItemKind.CONTROL, "button  button", "button button", "main", (0, 0, 9, 9)))
    named = view(replace(page.items[0], key="button Close button"))
    old = used(stop("button  button"), click("button  button", page, focus="button  button"))
    key = "button Close button"
    new = used(stop(key), click(key, named, focus=key))
    assert outcome_of_use(old, new, audit="color-contrast")[0] is Outcome.REJECTED
    assert outcome_of_use(old, new, audit="button-name")[0] is Outcome.NEEDS_DECISION
    content = check_content("button-name", [(page,)], (named,))
    assert content.outcome is Outcome.NEEDS_DECISION, content
    assert check_content("button-name", [(page,)], (view(),)).outcome is Outcome.REJECTED


def test_clicks_that_differ_by_themselves_are_ignored():
    first, again, now = (used(click("Roll", view(text(n)))) for n in ("one", "two", "three"))
    assert outcome_of_use(first, now, again)[0] is Outcome.PASSED
    stuck = used(click("Roll", None))
    assert outcome_of_use(first, stuck, again=stuck)[0] is Outcome.PASSED


def test_controls_beyond_the_limit_are_mentioned():
    page = used(stop("Buy"), untried=4)
    assert "4 more controls were not tried" in outcome_of_use(page, page)[1]
    assert outcome_of_use(used(), used())[0] is Outcome.NOT_NEEDED


# Lighthouse


def test_findings_join_both_modes():
    place = Place("p", "<p>", "Hi")
    runs = (failing(color_contrast=[place]), failing(Mode.DARK, color_contrast=[place]))
    (found,) = find_findings(runs)
    assert (found.id, found.modes, found.places) == ("color-contrast", BOTH, (place,))
    assert unstable_audits(runs) == []
    assert unstable_audits((*runs, AuditRun(Mode.LIGHT, 100, {}))) == ["color-contrast"]


def test_only_failed_audits_with_weight_count():
    node = {"selector": "p", "snippet": "<p>\n hi", "nodeLabel": "hi  there"}
    audits = {
        "bad": {"score": 0, "title": "Bad `x`", "details": {"items": [{"node": node}]}},
        "fine": {"score": 1, "title": "Fine"},
        "unused": {"score": None, "title": "Unused"},
        "advice": {"score": 0, "title": "Advice"},
    }
    refs = [{"id": name, "weight": 0 if name == "advice" else 3} for name in audits]
    category = {"score": 0.91, "auditRefs": refs}
    run = read_report({"categories": {"accessibility": category}, "audits": audits}, Mode.DARK)
    assert (run.score, list(run.failed)) == (91, ["bad"])
    assert run.failed["bad"].places == (Place("p", "<p> hi", "hi there"),)
