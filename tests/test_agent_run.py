"""실제 브라우저로 실행기와 전체 흐름을 확인한다."""

import json

import pytest

from agent.__main__ import main
from agent.executor import execute_on_app
from agent.models import Outcome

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
        ("page.evaluate(\"fetch('http://127.0.0.1:1').catch(() => 0)\")", Outcome.EXECUTION_ERROR),
    ],
)
def test_outcomes(line, outcome):
    assert execute_on_app(f"{HEADER}    {line}\n", ()).outcome is outcome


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
