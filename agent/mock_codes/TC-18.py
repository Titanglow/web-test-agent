from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader1")
    page.get_by_label("비밀번호").fill("book1234")
    page.get_by_role("button", name="로그인").click()
    page.get_by_test_id("book-row").filter(has_text="Python 자동화 레시피").get_by_role("button", name="대출").click()
    expect(page.get_by_role("status")).to_contain_text("Python 자동화 레시피")
    page.get_by_label("검색어").fill("레시피")
    page.get_by_role("button", name="검색").click()
    row = page.get_by_test_id("book-row").filter(has_text="Python 자동화 레시피")
    expect(row.get_by_test_id("book-status")).to_have_text("대출 중")
