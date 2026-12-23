from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader2")
    page.get_by_label("비밀번호").fill("page5678")
    page.get_by_role("button", name="로그인").click()
    page.get_by_test_id("book-row").filter(has_text="별을 세는 밤").get_by_role("button", name="대출").click()
    expect(page.get_by_role("status")).to_contain_text("별을 세는 밤")
    page.get_by_test_id("book-row").filter(has_text="테스트 설계 노트").get_by_role("button", name="대출").click()
    expect(page.get_by_role("status")).to_contain_text("테스트 설계 노트")
    page.get_by_role("link", name="내 대출").click()
    returned = page.get_by_test_id("loan-row").filter(has_text="별을 세는 밤")
    returned.get_by_role("button", name="반납").click()
    expect(returned).to_have_count(0)
    expect(page.get_by_test_id("loan-row").filter(has_text="테스트 설계 노트")).to_be_visible()
