from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader1")
    page.get_by_label("비밀번호").fill("book1234")
    page.get_by_role("button", name="로그인").click()
    page.get_by_test_id("book-row").filter(has_text="작은 정원의 사계절").get_by_role("button", name="대출").click()
    expect(page.get_by_role("status")).to_contain_text("작은 정원의 사계절")
    page.get_by_role("button", name="로그아웃").click()
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader2")
    page.get_by_label("비밀번호").fill("page5678")
    page.get_by_role("button", name="로그인").click()
    page.get_by_role("link", name="내 대출").click()
    expect(page.get_by_text("대출한 도서가 없습니다.")).to_be_visible()
