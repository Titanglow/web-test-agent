"""실제 브라우저로 실행기와 전체 흐름을 확인한다."""

import json
import threading
from contextlib import contextmanager

import pytest
from flask import Flask, request
from werkzeug.serving import make_server

from agent.__main__ import main
from agent.executor import execute_at, execute_on_app
from agent.models import Outcome
from library_app import create_app
from library_app.server import HOST, QuietHandler

HEADER = "from playwright.sync_api import expect\n\ndef run(page, base_url):\n    page.goto(f'{base_url}/login')\n"


@pytest.mark.parametrize(
    ("line", "outcome"),
    [
        ('expect(page.get_by_role("heading")).to_have_text("로그인")', Outcome.PASS),
        ('expect(page.get_by_role("heading")).to_have_text("다른 제목")', Outcome.FAIL),
        ('assert page.url == "x"', Outcome.FAIL),
        ('expect(page.locator("input")).to_have_text("x")', Outcome.EXECUTION_ERROR),
        ('page.get_by_role("button", name="없는 버튼").click()', Outcome.EXECUTION_ERROR),
        ("undefined_name", Outcome.EXECUTION_ERROR),
        ("import os; os._exit(3)", Outcome.EXECUTION_ERROR),
        # 검사를 우회했더라도 브라우저가 외부 접속을 막는다.
        ('page.goto("http://example.com")', Outcome.EXECUTION_ERROR),
    ],
)
def test_outcomes(line, outcome):
    assert execute_on_app(f"{HEADER}    {line}\n", ()).outcome is outcome


@contextmanager
def serve(app):
    server = make_server(HOST, 0, app, threaded=True, request_handler=QuietHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://{HOST}:{server.server_port}"
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.fixture
def outside():
    """접속하면 안 되는 서버. 받은 요청 경로를 기록한다."""
    app = Flask("outside")
    app.hits = []

    @app.before_request
    def record():
        app.hits.append(request.path)
        return "outside"

    with serve(app) as url:
        yield app, url


def test_script_injected_by_other_software_is_blocked_but_not_an_error(outside):
    """AdGuard 같은 프로그램은 http 페이지마다 자기 스크립트를 끼워 넣는다."""
    outside_app, outside_url = outside
    app = create_app()

    @app.after_request
    def inject(response):
        if response.mimetype == "text/html":
            script = f'<head><script src="{outside_url}/injected.js"></script>'
            response.set_data(response.get_data(as_text=True).replace("<head>", script))
        return response

    check = 'expect(page.get_by_role("heading")).to_have_text("%s")'
    with serve(app) as base_url:
        good = execute_at(f"{HEADER}    {check % '로그인'}\n", base_url)
        bad = execute_at(f"{HEADER}    {check % '다른 제목'}\n", base_url)
    assert (good.outcome, bad.outcome) == (Outcome.PASS, Outcome.FAIL)
    assert outside_app.hits == []


@pytest.mark.parametrize(
    "line",
    [
        'page.goto("{url}")',
        "page.evaluate(\"location.href = '{url}'\"); page.wait_for_timeout(500)",
    ],
)
def test_leaving_the_app_is_blocked_and_an_error(outside, line):
    outside_app, outside_url = outside
    result = execute_on_app(f"{HEADER}    {line.format(url=outside_url)}\n", ())
    assert result.outcome is Outcome.EXECUTION_ERROR
    assert "허용하지 않은 주소" in result.detail
    assert outside_app.hits == []


def test_hanging_code_is_stopped():
    result = execute_on_app("def run(page, base_url):\n    while True: pass\n", (), timeout=5)
    assert result.outcome is Outcome.EXECUTION_ERROR


def test_mock_run_end_to_end(tmp_path):
    main(["--provider", "mock", "--output", str(tmp_path)])
    folder = next(tmp_path.iterdir())
    data = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    assert data["metrics"]["bug_detection"] == {"count": 5, "total": 5}
    assert data["metrics"]["false_alarm"] == {"count": 0, "total": 15}
    assert data["metrics"]["generation_success"] == {"count": 10, "total": 10}
    assert data["metrics"]["execution_errors"] == {"count": 0, "total": 20}
    assert "Mock 모드 결과입니다" in (folder / "report.md").read_text(encoding="utf-8")
    assert len(list((folder / "generated").iterdir())) == 10


@pytest.mark.parametrize("testset", ["holdout", "holdout2"])
def test_mock_run_on_holdout(tmp_path, testset):
    main(["--provider", "mock", "--testset", testset, "--output", str(tmp_path)])
    data = json.loads(next(tmp_path.glob("*/results.json")).read_text(encoding="utf-8"))
    assert data["testset"] == testset
    assert data["metrics"]["bug_detection"] == {"count": 3, "total": 3}
    assert data["metrics"]["false_alarm"] == {"count": 0, "total": 7}
