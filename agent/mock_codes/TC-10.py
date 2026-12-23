from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader1")
    page.get_by_label("비밀번호").fill("book1234")
    page.get_by_role("button", name="로그인").click()
    page.get_by_test_id("book-row").filter(has_text="바다 건너 도서관").get_by_role("button", name="대출").click()
    expect(page.get_by_role("status")).to_contain_text("바다 건너 도서관")
    page.get_by_role("link", name="내 대출").click()
    loan = page.get_by_test_id("loan-row").filter(has_text="바다 건너 도서관")
    loan.get_by_role("button", name="반납").click()
    expect(loan).to_have_count(0)
    expect(page.get_by_text("대출한 도서가 없습니다.")).to_be_visible()
