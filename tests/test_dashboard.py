"""대시보드를 브라우저 화면 없이 Streamlit 테스트 도구로 확인한다."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from agent import generators

DASHBOARD = str(Path(__file__).parent.parent / "dashboard.py")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENT_REPORT_DIR", str(tmp_path))
    return AppTest.from_file(DASHBOARD, default_timeout=60).run()


def test_starts_without_results(app):
    assert not app.exception
    assert not app.metric
    assert not app.button[0].disabled


def test_mock_run_shows_results(app):
    app.multiselect[0].select("TC-02")
    app.button[0].click().run()
    assert not app.exception
    assert [metric.value for metric in app.metric] == ["1/1", "0/1", "1/1", "0/2"]
    table = app.dataframe[0].value
    assert table.iloc[0].tolist() == ["TC-02", "틀린 비밀번호로 로그인 거부", "🟢 PASS", "🔴 FAIL", 1]
    assert "LLM 성능 수치가 아닙니다" in app.info[0].value
    assert len(app.dataframe[1].value) == 1

    # 다시 실행하면 새 결과가 선택되고 비교표에 쌓인다.
    app.multiselect[0].unselect("TC-02").select("TC-01")
    app.button[0].click().run()
    assert not app.exception
    assert app.dataframe[0].value.iloc[0]["TC"] == "TC-01"
    assert len(app.dataframe[1].value) == 2


def test_holdout_testcases_can_be_run(app):
    app.radio[1].set_value("holdout").run()
    app.multiselect[0].select("TC-15")
    app.button[0].click().run()
    assert not app.exception
    assert app.dataframe[0].value.iloc[0]["TC"] == "TC-15"
    assert app.dataframe[1].value.iloc[0]["TC 묶음"] == "검증용 새 TC 5개"


def test_ollama_not_running_disables_the_button(app, monkeypatch):
    def refuse(url, timeout=3):
        raise generators.GenerationError("연결 실패")

    monkeypatch.setattr(generators, "list_ollama_models", refuse)
    app.radio[0].set_value("ollama").run()
    assert not app.exception
    assert "연결 실패" in app.error[0].value
    assert app.button[0].disabled


def test_ollama_lists_installed_models(app, monkeypatch):
    monkeypatch.setattr(generators, "list_ollama_models", lambda url: ["a:1b", "qwen2.5-coder:3b"])
    app.radio[0].set_value("ollama").run()
    assert app.sidebar.selectbox[0].value == "qwen2.5-coder:3b"
    assert not app.button[0].disabled


def test_broken_result_folders_are_ignored(app, tmp_path):
    (tmp_path / "empty").mkdir()
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "results.json").write_text("{", encoding="utf-8")
    app.run()
    assert not app.exception and not app.metric
