"""가짜 회원과 도서. 전부 지어낸 데이터다."""

from dataclasses import dataclass


@dataclass(frozen=True)
class User:
    user_id: str
    password: str
    name: str


@dataclass(frozen=True)
class Book:
    book_id: int
    title: str
    author: str


USERS = {
    "reader1": User("reader1", "book1234", "김독서"),
    "reader2": User("reader2", "page5678", "이책방"),
}

BOOKS = {
    book.book_id: book
    for book in (
        Book(1, "Python 첫걸음", "한가람"),
        Book(2, "Python 자동화 레시피", "오세찬"),
        Book(3, "테스트 설계 노트", "한가람"),
        Book(4, "별을 세는 밤", "윤서리"),
        Book(5, "바다 건너 도서관", "문하늘"),
        Book(6, "작은 정원의 사계절", "윤서리"),
    )
}
