"""TC에 없는 앱 기본 동작을 브라우저 없이 확인한다."""

import pytest

from library_app import ALL_BUGS, create_app


def login(client, user_id="reader1", password="book1234"):
    return client.post("/login", data={"user_id": user_id, "password": password})


@pytest.mark.parametrize("path", ["/books", "/loans"])
def test_login_required(path):
    response = create_app().test_client().get(path)
    assert response.status_code == 302
    assert response.location == "/login"


def test_unknown_user_is_rejected_even_with_bugs():
    assert login(create_app(ALL_BUGS).test_client(), "nobody", "x").status_code == 401


def test_logout():
    client = create_app().test_client()
    login(client)
    client.post("/logout")
    assert client.get("/books").status_code == 302


def test_cannot_borrow_a_book_someone_else_has():
    app = create_app()
    first, second = app.test_client(), app.test_client()
    login(first)
    login(second, "reader2", "page5678")
    first.post("/books/1/borrow")
    page = second.post("/books/1/borrow", follow_redirects=True).text
    assert "이미 대출 중인 도서입니다." in page
    assert "대출한 도서가 없습니다." in second.get("/loans").text


def test_cannot_return_someone_elses_book():
    app = create_app()
    first, second = app.test_client(), app.test_client()
    login(first)
    login(second, "reader2", "page5678")
    first.post("/books/1/borrow")
    second.post("/loans/1/return")
    assert "Python 첫걸음" in first.get("/loans").text


def test_each_app_starts_with_no_loans():
    used = create_app().test_client()
    login(used)
    used.post("/books/1/borrow")
    fresh = create_app().test_client()
    login(fresh)
    assert "대출한 도서가 없습니다." in fresh.get("/loans").text
