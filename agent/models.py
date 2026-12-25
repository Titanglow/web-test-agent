from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Outcome(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    EXECUTION_ERROR = "실행 오류"
    GENERATION_FAILED = "생성 실패"


@dataclass(frozen=True)
class TestCase:
    __test__ = False  # pytest가 테스트 클래스로 착각하지 않게 한다.

    id: str
    title: str
    precondition: str
    steps: tuple[str, ...]
    expected: str

    @classmethod
    def from_dict(cls, raw: dict) -> TestCase:
        fields = ("id", "title", "precondition", "steps", "expected")
        missing = [name for name in fields if not raw.get(name)]
        if missing:
            raise ValueError(f"TC에 빠진 항목이 있습니다: {', '.join(missing)} ({raw.get('id', '?')})")
        return cls(
            id=raw["id"],
            title=raw["title"],
            precondition=raw["precondition"],
            steps=tuple(raw["steps"]),
            expected=raw["expected"],
        )


@dataclass
class RunResult:
    outcome: Outcome
    detail: str = ""
    explanation: str = ""


@dataclass
class TestCaseResult:
    __test__ = False

    testcase: TestCase
    code: str
    attempts: int
    problems: list[str] = field(default_factory=list)  # 마지막 코드에 남은 문제
    first_problems: list[str] = field(default_factory=list)  # 재생성을 부른 문제
    first_error: str = ""  # 실행한 뒤 코드를 다시 쓰게 한 실행 오류
    runs: dict[str, RunResult] = field(default_factory=dict)  # 앱 버전 -> 결과

    @property
    def generated(self) -> bool:
        return bool(self.code) and not self.problems
