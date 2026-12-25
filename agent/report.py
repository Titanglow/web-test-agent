"""결과를 Markdown과 JSON으로 저장한다."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from .metrics import BUGGY, NORMAL, Metrics, Ratio
from .models import TestCaseResult
from .prompts import PROMPT_VERSION

MOCK_NOTICE = (
    "> **Mock 모드 결과입니다.** 사람이 미리 써 둔 코드를 실행했으므로 LLM 성능 수치가 아닙니다."
)


def render_markdown(
    results: list[TestCaseResult], metrics: Metrics, generator_name: str, testset: str
) -> str:
    lines = ["# 웹 테스트 에이전트 결과", ""]
    lines += [f"코드 생성: `{generator_name}` · TC 묶음: `{testset}`", ""]
    if generator_name == "mock":
        lines += [MOCK_NOTICE, ""]
    lines += [
        "## 결과표",
        "",
        "| 지표 | 값 |",
        "|---|---|",
        f"| 심은 버그 발견율 | {metrics.bug_detection} |",
        f"| 정상 기능 오신고율 | {metrics.false_alarm} |",
        f"| 코드 생성 성공률 | {metrics.generation_success} |",
        f"| 첫 시도 생성 성공률 | {metrics.first_try_success} |",
        f"| 실행 오류 | {metrics.execution_errors} |",
        "",
        f"정상 버전에서 실행 오류가 나 코드를 다시 쓰게 한 TC: {sum(bool(r.first_error) for r in results)}개",
        "",
        "## TC별 결과",
        "",
        f"| TC | 제목 | {NORMAL} | {BUGGY} | 생성 시도 |",
        "|---|---|---|---|---|",
    ]
    for result in results:
        tc = result.testcase
        lines.append(
            f"| {tc.id} | {tc.title} | {result.runs[NORMAL].outcome.value} "
            f"| {result.runs[BUGGY].outcome.value} | {result.attempts} |"
        )

    details = []
    for result in results:
        for version, run in result.runs.items():
            if run.detail:
                details += [
                    f"### {result.testcase.id} · {version} · {run.outcome.value}",
                    "",
                    f"기대결과: {result.testcase.expected}",
                    "",
                    "````text",
                    run.detail.strip(),
                    "````",
                    "",
                ]
                if run.explanation:
                    details += [f"원인 설명(LLM, 참고용): {run.explanation}", ""]
    if details:
        lines += ["", "## PASS가 아닌 결과", "", *details]
    return "\n".join(lines).rstrip() + "\n"


def save_report(
    folder: Path,
    results: list[TestCaseResult],
    metrics: Metrics,
    generator_name: str,
    testset: str,
    created_at: datetime,
    elapsed_sec: float,
) -> None:
    code_folder = folder / "generated"
    code_folder.mkdir(parents=True)
    for result in results:
        if result.code:
            (code_folder / f"{result.testcase.id}.py").write_text(result.code, encoding="utf-8")

    data = {
        "generator": generator_name,
        "testset": testset,
        "prompt_version": None if generator_name == "mock" else PROMPT_VERSION,
        "created_at": created_at.isoformat(timespec="seconds"),
        "elapsed_sec": round(elapsed_sec, 1),
        "metrics": asdict(metrics),
        "results": [asdict(result) for result in results],
    }
    (folder / "results.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (folder / "report.md").write_text(
        render_markdown(results, metrics, generator_name, testset), encoding="utf-8"
    )


def load_run(folder: Path) -> dict:
    return json.loads((folder / "results.json").read_text(encoding="utf-8"))


def load_runs(output: Path) -> dict[str, dict]:
    """저장된 실행을 최신순으로 읽는다. 폴더 이름 -> 결과. 읽을 수 없는 폴더는 건너뛴다."""
    runs = {}
    folders = sorted(output.iterdir(), reverse=True) if output.is_dir() else []
    for folder in folders:
        try:
            run = load_run(folder)
        except (OSError, ValueError):
            continue
        if {"generator", "created_at", "elapsed_sec", "metrics", "results"} <= run.keys():
            runs[folder.name] = run
    return runs


def format_ratio(ratio: dict) -> str:
    return str(Ratio(**ratio))
