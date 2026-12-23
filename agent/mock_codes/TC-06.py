from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader1")
    page.get_by_label("비밀번호").fill("book1234")
    page.get_by_role("button", name="로그인").click()
    page.get_by_label("검색어").fill("없는책이름")
    page.get_by_role("button", name="검색").click()
    expect(page.get_by_test_id("no-result")).to_have_text("검색 결과가 없습니다.")
