"""사람이 쓴 TC별 기준 Playwright 코드.

TC와 정답표가 맞는지 확인하는 용도다. 에이전트가 만드는 코드와는 무관하다.
"""

from playwright.sync_api import Page, expect

from agent.generators import MOCK_CODE_DIR

TIMEOUT_MS = 2000


def _login(page: Page, base_url: str, password: str = "book1234") -> None:
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader1")
    page.get_by_label("비밀번호").fill(password)
    page.get_by_role("button", name="로그인").click()


def _search(page: Page, query: str) -> None:
    page.get_by_label("검색어").fill(query)
    page.get_by_role("button", name="검색").click()


def _book_row(page: Page, title: str):
    return page.get_by_test_id("book-row").filter(has_text=title)


def _borrow(page: Page, title: str) -> None:
    _book_row(page, title).get_by_role("button", name="대출").click()
    expect(page.get_by_test_id("message")).to_be_visible(timeout=TIMEOUT_MS)


def _expect_titles(page: Page, titles: list[str]) -> None:
    title_cells = page.get_by_test_id("book-row").locator("td:first-child")
    expect(title_cells).to_have_text(titles, timeout=TIMEOUT_MS)


def tc_01(page: Page, base_url: str) -> None:
    _login(page, base_url)
    expect(page.get_by_role("heading", name="도서 검색")).to_be_visible(timeout=TIMEOUT_MS)
    expect(page.get_by_test_id("user-name")).to_have_text("김독서님", timeout=TIMEOUT_MS)


def tc_02(page: Page, base_url: str) -> None:
    _login(page, base_url, password="wrong0000")
    expect(page.get_by_role("alert")).to_have_text(
        "아이디 또는 비밀번호가 올바르지 않습니다.", timeout=TIMEOUT_MS
    )


def tc_03(page: Page, base_url: str) -> None:
    _login(page, base_url)
    _search(page, "정원")
    _expect_titles(page, ["작은 정원의 사계절"])


def tc_04(page: Page, base_url: str) -> None:
    _login(page, base_url)
    _search(page, "윤서리")
    _expect_titles(page, ["별을 세는 밤", "작은 정원의 사계절"])


def tc_05(page: Page, base_url: str) -> None:
    _login(page, base_url)
    _search(page, "python")
    _expect_titles(page, ["Python 첫걸음", "Python 자동화 레시피"])


def tc_06(page: Page, base_url: str) -> None:
    _login(page, base_url)
    _search(page, "없는책이름")
    expect(page.get_by_text("검색 결과가 없습니다.")).to_be_visible(timeout=TIMEOUT_MS)


def tc_07(page: Page, base_url: str) -> None:
    _login(page, base_url)
    _borrow(page, "별을 세는 밤")
    page.get_by_role("link", name="내 대출").click()
    expect(page.get_by_test_id("loan-row")).to_contain_text("별을 세는 밤", timeout=TIMEOUT_MS)


def tc_08(page: Page, base_url: str) -> None:
    _login(page, base_url)
    _borrow(page, "테스트 설계 노트")
    status = _book_row(page, "테스트 설계 노트").get_by_test_id("book-status")
    expect(status).to_have_text("대출 중", timeout=TIMEOUT_MS)


def tc_09(page: Page, base_url: str) -> None:
    _login(page, base_url)
    for title in ("Python 첫걸음", "테스트 설계 노트", "별을 세는 밤", "바다 건너 도서관"):
        _borrow(page, title)
    expect(page.get_by_role("alert")).to_have_text(
        "대출은 최대 3권까지 가능합니다.", timeout=TIMEOUT_MS
    )


def tc_10(page: Page, base_url: str) -> None:
    _login(page, base_url)
    _borrow(page, "바다 건너 도서관")
    page.get_by_role("link", name="내 대출").click()
    page.get_by_test_id("loan-row").filter(has_text="바다 건너 도서관").get_by_role(
        "button", name="반납"
    ).click()
    expect(page.get_by_text("대출한 도서가 없습니다.")).to_be_visible(timeout=TIMEOUT_MS)
    expect(page.get_by_test_id("loan-row")).to_have_count(0, timeout=TIMEOUT_MS)


def _mock_run(tc_id: str):
    namespace: dict = {}
    exec((MOCK_CODE_DIR / f"{tc_id}.py").read_text(encoding="utf-8"), namespace)
    return namespace["run"]


REFERENCE = {
    **{f"TC-{number:02d}": globals()[f"tc_{number:02d}"] for number in range(1, 11)},
    # 검증용 TC는 사람이 쓴 Mock 코드를 기준 코드로 함께 쓴다.
    **{f"TC-{number}": _mock_run(f"TC-{number}") for number in range(11, 21)},
}
