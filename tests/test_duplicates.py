from __future__ import annotations

from conftest import find

from architect.features.scan.domain.models import Verdict

TOTAL = """
def total(items):
    result = 0
    for item in items:
        if item.active:
            result += item.price
    return result

print(total)
"""


def test_renamed_copy_is_a_candidate(duplicates):
    copy = '''
    def add_up(rows: list) -> int:
        """Another docstring."""
        acc: int = 0
        for row in rows:
            if row.active:
                acc += row.price
        return acc

    print(add_up)
    '''
    finding = find(duplicates({"a.py": TOTAL, "b.py": copy}), "add_up = total")
    assert finding.verdict is Verdict.CANDIDATE
    assert [str(loc) for loc in finding.locations] == ["a.py:1", "b.py:1"]


def test_swapped_variables_are_not_the_same(duplicates):
    code = """
    def first(a, b):
        x = a * 2
        y = b * 3
        if x > y:
            return x - y
        return 0

    def second(a, b):
        x = a * 2
        y = b * 3
        if x > y:
            return y - x
        return 0

    print(first, second)
    """
    finding = find(duplicates({"a.py": code}), "first ~ second")
    assert finding.verdict is Verdict.REVIEW
    assert "-        return x - y" in finding.detail
    assert "+        return y - x" in finding.detail


def test_small_but_important_difference_is_shown(duplicates):
    other = TOTAL.replace("total", "total_all").replace("result += item", "result -= item")
    finding = find(duplicates({"a.py": TOTAL, "b.py": other}), "total ~ total_all")
    assert finding.verdict is Verdict.REVIEW
    assert "result -= item.price" in finding.detail


def test_same_text_with_different_meaning_needs_review(duplicates):
    body = """
    def price(items):
        result = 0
        for item in items:
            result += item * RATE
        return round(result)

    print(price)
    """
    files = {"a.py": "RATE = 1\n" + _flat(body), "b.py": "RATE = 2\n" + _flat(body)}
    finding = find(duplicates(files), "price")
    assert finding.verdict is Verdict.REVIEW
    assert "`RATE` refers to different things in each file" in finding.doubts


def test_name_used_by_only_one_copy_is_not_called_ambiguous(duplicates):
    other = TOTAL.replace("total", "total_all").replace("item.active", "active(item)")
    finding = find(duplicates({"a.py": TOTAL + other}), "total ~ total_all")
    assert len(finding.doubts) == 1


def test_same_import_in_both_files_raises_no_doubt(duplicates):
    body = "import math\n" + _flat("""
    def norm(items):
        result = 0
        for item in items:
            result += item * item
        return math.sqrt(result)

    print(norm)
    """)
    finding = find(duplicates({"a.py": body, "b.py": body}), "norm")
    assert finding.verdict is Verdict.CANDIDATE


def test_copied_class_is_one_finding(duplicates):
    method = """
    def NAME(self, items):
        for item in items:
            if item:
                self.NAME_last = item
        return self.NAME_last
"""
    shared = "class Box:" + "".join(method.replace("NAME", n) for n in ("one", "two", "three"))
    extra = "\n    def four(self):\n        return 4\n"
    findings = duplicates({"a.py": shared, "b.py": shared + extra})
    (finding,) = findings
    assert finding.title == "same class written more than once"
    assert finding.verdict is Verdict.REVIEW
    assert "four" in finding.doubts[0]


def test_tiny_and_test_functions_are_ignored(duplicates):
    files = {
        "a.py": "def a():\n    return 1\n\ndef b():\n    return 1\n\nprint(a, b)\n",
        "tests/test_a.py": TOTAL + TOTAL.replace("total", "again"),
    }
    assert duplicates(files) == []


def test_copied_block_inside_different_functions(duplicates):
    block = "\n".join(f"    value_{n} = load({n}) + offset" for n in range(10))
    one = f"def one(offset, load):\n    print('one')\n{block}\n    return value_9\n\nprint(one)\n"
    two = (
        "def two(offset, load, extra):\n    for step in extra:\n        print(step, extra)\n"
        "        print('two')\n    while extra:\n        extra.pop()\n"
        "        print('three')\n"
        f"{block}\n    print(offset)\n    print(extra)\n    print(load)\n"
        "    return [value_1]\n\nprint(two)\n"
    )
    findings = duplicates({"a.py": one, "b.py": two})
    (finding,) = findings
    assert finding.title == "copied block of lines"
    assert (finding.locations[0].line, finding.locations[0].end_line) == (3, 12)


def _flat(text: str) -> str:
    return "\n".join(line[4:] for line in text.strip("\n").splitlines()) + "\n"
