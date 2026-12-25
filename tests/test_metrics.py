from agent.metrics import BUGGY, NORMAL, Ratio, compute_metrics
from agent.models import Outcome, RunResult, TestCase, TestCaseResult
from agent.report import render_markdown

P, F, E, G = Outcome.PASS, Outcome.FAIL, Outcome.EXECUTION_ERROR, Outcome.GENERATION_FAILED


def result(tc_id, normal, buggy, attempts=1):
    failed = normal is G
    return TestCaseResult(
        testcase=TestCase(tc_id, "제목", "p", ("s",), "e"),
        code="code",
        attempts=attempts,
        problems=["문제"] if failed else [],
        runs={
            NORMAL: RunResult(normal, "" if normal is P else "상세"),
            BUGGY: RunResult(buggy, "" if buggy is P else "상세"),
        },
    )


RESULTS = [
    result("A", P, F),  # 버그 발견
    result("B", F, F),  # 항상 실패하므로 발견이 아니라 오신고
    result("C", P, E),  # 실행 오류는 발견이 아니다
    result("D", P, F, attempts=2),  # 버그와 무관한 TC의 오신고
    result("E", G, G, attempts=2),
]
METRICS = compute_metrics(RESULTS, {"BUG-1": "A", "BUG-2": "B", "BUG-3": "C"})


def test_metrics():
    assert METRICS.bug_detection == Ratio(1, 3)
    assert METRICS.false_alarm == Ratio(2, 5)
    assert METRICS.generation_success == Ratio(4, 5)
    assert METRICS.first_try_success == Ratio(3, 5)
    assert METRICS.execution_errors == Ratio(1, 8)


def test_failed_generation_is_not_reported_as_zero_false_alarms():
    metrics = compute_metrics([result("A", G, G)], {"BUG-1": "A"})
    assert str(metrics.false_alarm) == str(metrics.execution_errors) == "0/0 (-)"
    assert metrics.bug_detection == Ratio(0, 1)


def test_report_shows_each_outcome_and_labels_mock():
    report = render_markdown(RESULTS, METRICS, "mock", "library")
    assert "LLM 성능 수치가 아닙니다" in report
    assert "| C | 제목 | PASS | 실행 오류 | 1 |" in report
    assert "| E | 제목 | 생성 실패 | 생성 실패 | 2 |" in report
    assert "Mock" not in render_markdown(RESULTS, METRICS, "ollama:m", "library")


def test_rewrite_after_execution_error_still_counts_as_first_try():
    rewritten = result("A", P, F, attempts=2)
    rewritten.first_error = "오류"
    assert compute_metrics([rewritten], {}).first_try_success == Ratio(1, 1)
