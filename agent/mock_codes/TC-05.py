from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader1")
    page.get_by_label("비밀번호").fill("book1234")
    page.get_by_role("button", name="로그인").click()
    page.get_by_label("검색어").fill("python")
    page.get_by_role("button", name="검색").click()
    titles = page.get_by_test_id("book-row").locator("td:first-child")
    expect(titles).to_have_text(["Python 첫걸음", "Python 자동화 레시피"])
