from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("reader1")
    page.get_by_label("비밀번호").fill("book1234")
    page.get_by_role("button", name="로그인").click()
    for title in ["Python 첫걸음", "테스트 설계 노트", "별을 세는 밤"]:
        page.get_by_test_id("book-row").filter(has_text=title).get_by_role("button", name="대출").click()
        expect(page.get_by_role("status")).to_contain_text(title)
    page.get_by_test_id("book-row").filter(has_text="바다 건너 도서관").get_by_role("button", name="대출").click()
    expect(page.get_by_role("alert")).to_have_text("대출은 최대 3권까지 가능합니다.")
