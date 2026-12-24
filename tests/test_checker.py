from dataclasses import replace

import pytest

from agent.checker import check_code, dropped_values
from agent.generators import MockGenerator
from agent.models import TestCase
from agent.pipeline import TESTSETS, load_testcases

TC = TestCase("TC-X", "제목", "없음", ("한다",), '"대출 중"으로 표시된다.')
GOOD = 'expect(page.get_by_test_id("book-status")).to_have_text("대출 중")'


def code(*lines, header="from playwright.sync_api import expect"):
    body = "\n".join(f"    {line}" for line in lines)
    return f"{header}\n\ndef run(page, base_url):\n{body}\n"


@pytest.mark.parametrize(
    "lines",
    [
        [GOOD],
        ['page.goto(f"{base_url}/books")', GOOD],
        ['page.goto(base_url + "/books")', GOOD],
        ['status = page.get_by_test_id("s").inner_text()', 'assert status == "대출 중"'],
        ['wanted = "대출 중"', 'for text in [wanted]:', '    expect(page.locator("td")).to_contain_text(text)'],
    ],
)
def test_accepts_real_checks(lines):
    assert check_code(code(*lines), TC) == []


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        (['page.get_by_text("대출 중").click()'], "assert 또는 expect가 없다"),
        (['assert "대출 중" == "대출 중"'], "assert 또는 expect가 없다"),
        (['assert page.get_by_text("대출 중").is_visible() or True'], "assert 또는 expect가 없다"),
        (['for row in page.locator("tr").all():', '    expect(row).to_have_text("대출 중")'], "assert 또는 expect가 없다"),
        (['expect(page.get_by_text("대출 중"))'], "assert 또는 expect가 없다"),
        (['expect(page.locator("table")).to_be_visible()'], '"대출 중" 문구를 확인하는'),
        (['expect(page.locator("td")).to_equal("대출 중")'], "Playwright에 없는 확인 메서드: to_equal"),
        (['page.get_by_text("x").parent()', GOOD], "허용하지 않는 속성 또는 메서드: parent"),
        (["try:", f"    {GOOD}", "except AssertionError:", "    print(1)"], "try"),
        (["if False:", f"    {GOOD}"], "if"),
        (["return", GOOD], "return"),
    ],
)
def test_rejects_missing_or_empty_checks(lines, message):
    assert any(message in problem for problem in check_code(code(*lines), TC))


@pytest.mark.parametrize(
    "line",
    [
        'page.goto("https://example.com")',
        'page.goto("/login")',
        'page.goto(f"http://{base_url}")',
        'page.goto("java" + "script:alert(1)")',
        'page.evaluate("1")',
        "page.context.new_page()",
        "page.request",
        'page.route("**", print)',
        'open("x")',
        'eval("1")',
        "__import__('os')",
        "().__class__",
        "g = page.goto",
        "page = 1",
    ],
)
def test_rejects_unsafe_code(line):
    assert check_code(code(line, GOOD), TC)


@pytest.mark.parametrize(
    "header",
    [
        "import os",
        "import re as expect",
        "from playwright.sync_api import sync_playwright, expect",
        "from playwright.sync_api import expect\nX = 1",
    ],
)
def test_rejects_unsafe_module_code(header):
    assert check_code(code(GOOD, header=header), TC)


@pytest.mark.parametrize("text", ["def run(page:", "", "def test(page):\n    pass\n"])
def test_rejects_malformed_code(text):
    assert check_code(text, TC)


LOGIN = 'page.get_by_role("button", name="로그인").click()'
BORROW = 'page.get_by_test_id("book-row").get_by_role("button", name="대출").click()'


@pytest.mark.parametrize(
    ("precondition", "lines", "missing"),
    [
        ("reader1로 로그인했고 책을 대출했다.", [LOGIN, BORROW], []),
        ("reader1로 로그인했고 책을 대출했다.", [LOGIN], ["대출"]),
        ("reader1로 로그인했다.", [BORROW], ["로그인"]),
        ("reader1로 로그인해 책을 대출한 뒤 로그아웃했다.", [LOGIN, BORROW], ["로그아웃"]),
        ("로그아웃 상태로 로그인 화면에 있다.", [], []),
        ("회원이 대출한 도서가 하나도 없는 상태", [], []),
        ("reader1로 로그인했고 대출한 도서가 없다.", [LOGIN], []),
        ("대출한 도서가 있고 반납한 도서는 없다.", [], ["대출"]),
        # 버튼을 변수에 담아 눌러도 알아본다. 확인만 하고 누르지 않은 것은 인정하지 않는다.
        ("대출했다.", ['b = page.get_by_role("button", name="대출")', "b.click()"], []),
        ("대출했다.", ['expect(page.get_by_text("대출")).to_be_visible()'], ["대출"]),
    ],
)
def test_precondition_must_be_performed(precondition, lines, missing):
    tc = TestCase("TC-X", "제목", precondition, ("한다",), TC.expected)
    problems = check_code(code(*lines, GOOD), tc)
    assert len(problems) == len(missing)
    for name, problem in zip(missing, problems):
        assert f"사전조건에 적힌 {name}을" in problem


@pytest.mark.parametrize("testset", TESTSETS)
def test_handwritten_code_passes(testset):
    for raw in load_testcases(testset):
        tc = TestCase.from_dict(raw)
        assert check_code(MockGenerator().generate(tc, "", []), tc) == []


@pytest.mark.parametrize(
    ("old", "new", "dropped"),
    [
        ('"7명"', '"7"', []),  # 단위만 뺀 것은 값을 바꾼 것이 아니다.
        ('"7"', '"6"', ["7"]),
        ('"7"', '"17:00"', ["7"]),
        ('"08:00"', '"09:00"', ["08:00"]),
        ('"노을"', '"바다"', ["노을"]),
        ('"x"', '"y"', []),  # 이전 코드에도 없던 값은 보지 않는다.
    ],
)
def test_dropped_values(old, new, dropped):
    tc = replace(TC, steps=("회의실 '노을'을 '08:00'부터 고른다.", "참석 인원을 7명으로 입력한다."))
    assert dropped_values(old, new, tc) == dropped
