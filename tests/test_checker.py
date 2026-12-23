import pytest

from agent.checker import check_code
from agent.models import TestCase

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
