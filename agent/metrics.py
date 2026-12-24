"""정답표와 비교해 결과표 수치를 낸다."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Outcome, TestCaseResult

NORMAL = "정상"
BUGGY = "버그 5개"


@dataclass(frozen=True)
class Ratio:
    count: int
    total: int

    def __str__(self) -> str:
        percent = f"{self.count / self.total:.0%}" if self.total else "-"
        return f"{self.count}/{self.total} ({percent})"


@dataclass(frozen=True)
class Metrics:
    bug_detection: Ratio
    false_alarm: Ratio
    generation_success: Ratio
    first_try_success: Ratio
    execution_errors: Ratio


def compute_metrics(results: list[TestCaseResult], caught_by: dict[str, str]) -> Metrics:
    """caught_by: 버그 ID -> 그 버그를 잡아야 하는 TC ID"""
    outcomes = {
        (result.testcase.id, version): run.outcome
        for result in results
        for version, run in result.runs.items()
    }
    # 정상 버전에서도 FAIL이면 버그를 알아본 것이 아니므로 발견으로 치지 않는다.
    detected = sum(
        outcomes.get((tc_id, BUGGY)) is Outcome.FAIL
        and outcomes.get((tc_id, NORMAL)) is Outcome.PASS
        for tc_id in caught_by.values()
    )
    bug_testcases = set(caught_by.values())
    # 판정이 나지 않은 실행을 분모에 넣으면 전부 실패한 모델의 오신고율이 0%로 보인다.
    should_pass = [
        outcome
        for (tc_id, version), outcome in outcomes.items()
        if (version == NORMAL or tc_id not in bug_testcases)
        and outcome in (Outcome.PASS, Outcome.FAIL)
    ]
    executed = [o for o in outcomes.values() if o is not Outcome.GENERATION_FAILED]
    return Metrics(
        bug_detection=Ratio(detected, len(caught_by)),
        false_alarm=Ratio(should_pass.count(Outcome.FAIL), len(should_pass)),
        generation_success=Ratio(sum(r.generated for r in results), len(results)),
        first_try_success=Ratio(
            # 실행 오류로 다시 쓴 횟수는 빼고, 첫 코드가 검사를 통과했는지만 본다.
            sum(r.generated and r.attempts - bool(r.first_error) == 1 for r in results),
            len(results),
        ),
        execution_errors=Ratio(executed.count(Outcome.EXECUTION_ERROR), len(executed)),
    )
