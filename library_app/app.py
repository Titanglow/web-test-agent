from __future__ import annotations

import os
from collections.abc import Iterable
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for

from .bugs import Bug
from .data import BOOKS, USERS, Book

LOAN_LIMIT = 3


def create_app(bugs: Iterable[Bug] = ()) -> Flask:
    """도서관 앱을 만든다. 대출 상태는 앱 인스턴스마다 새로 시작한다."""
    active_bugs = frozenset(bugs)
    loans: dict[int, str] = {}  # book_id -> user_id

    app = Flask(__name__)
    app.secret_key = os.urandom(32)

    def login_required(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if session.get("user_id") not in USERS:
                flash("로그인이 필요합니다.", "error")
                return redirect(url_for("login"))
            return view(*args, **kwargs)

        return wrapper

    def matches(book: Book, query: str) -> bool:
        fields = [book.title]
        if Bug.AUTHOR_SEARCH_BROKEN not in active_bugs:
            fields.append(book.author)
        if Bug.CASE_SENSITIVE_SEARCH in active_bugs:
            return any(query in field for field in fields)
        return any(query.casefold() in field.casefold() for field in fields)

    def shown_as_borrowed(book_id: int) -> bool:
        if Bug.STATUS_NOT_UPDATED in active_bugs:
            return False
        return book_id in loans

    @app.context_processor
    def inject_user():
        return {"current_user": USERS.get(session.get("user_id"))}

    @app.get("/")
    def index():
        return redirect(url_for("books"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html")

        user = USERS.get(request.form.get("user_id", "").strip())
        password_ok = user is not None and (
            user.password == request.form.get("password", "")
            or Bug.WRONG_PASSWORD_ACCEPTED in active_bugs
        )
        if not password_ok:
            flash("아이디 또는 비밀번호가 올바르지 않습니다.", "error")
            return render_template("login.html"), 401

        session.clear()
        session["user_id"] = user.user_id
        return redirect(url_for("books"))

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/books")
    @login_required
    def books():
        query = request.args.get("q", "").strip()
        found = [
            {"book": book, "borrowed": shown_as_borrowed(book.book_id)}
            for book in BOOKS.values()
            if matches(book, query)
        ]
        return render_template("books.html", query=query, found=found)

    @app.post("/books/<int:book_id>/borrow")
    @login_required
    def borrow(book_id: int):
        user_id = session["user_id"]
        my_loan_count = sum(owner == user_id for owner in loans.values())

        if book_id not in BOOKS:
            flash("없는 도서입니다.", "error")
        elif book_id in loans:
            flash("이미 대출 중인 도서입니다.", "error")
        elif my_loan_count >= LOAN_LIMIT and Bug.LOAN_LIMIT_IGNORED not in active_bugs:
            flash(f"대출은 최대 {LOAN_LIMIT}권까지 가능합니다.", "error")
        else:
            loans[book_id] = user_id
            flash(f"'{BOOKS[book_id].title}' 도서를 대출했습니다.", "success")
        return redirect(url_for("books"))

    @app.get("/loans")
    @login_required
    def my_loans():
        user_id = session["user_id"]
        mine = [BOOKS[book_id] for book_id, owner in loans.items() if owner == user_id]
        return render_template("loans.html", mine=mine, limit=LOAN_LIMIT)

    @app.post("/loans/<int:book_id>/return")
    @login_required
    def return_book(book_id: int):
        if loans.get(book_id) != session["user_id"]:
            flash("대출한 도서가 아닙니다.", "error")
        else:
            del loans[book_id]
            flash(f"'{BOOKS[book_id].title}' 도서를 반납했습니다.", "success")
        return redirect(url_for("my_loans"))

    return app
