"""python -m agent [--provider mock|ollama] [--model 이름] [--tc TC-01 ...]"""

from __future__ import annotations

import argparse
from pathlib import Path

from .models import TestCaseResult
from .pipeline import (
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_URL,
    DEFAULT_PROVIDER,
    PROVIDERS,
    REPORT_DIR,
    TESTSETS,
    load_testcases,
    make_generator,
    run_testcases,
)
from .report import format_ratio, load_run


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="자연어 TC로 웹 테스트를 만들고 실행한다")
    parser.add_argument("--provider", choices=PROVIDERS, default=DEFAULT_PROVIDER)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--testset", choices=TESTSETS, default="library")
    parser.add_argument("--tc", nargs="+", metavar="ID", help="일부 TC만 실행")
    parser.add_argument("--output", type=Path, default=REPORT_DIR)
    args = parser.parse_args(argv)
    if args.provider not in PROVIDERS:  # 환경변수 기본값은 choices 검사를 받지 않는다.
        parser.error(f"AGENT_PROVIDER 값이 잘못되었습니다: {args.provider}")
    return args


def print_result(result: TestCaseResult) -> None:
    outcomes = ", ".join(f"{name} {run.outcome.value}" for name, run in result.runs.items())
    print(f"{result.testcase.id} {result.testcase.title}: {outcomes}", flush=True)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    testcases = load_testcases(args.testset)
    if args.tc:
        unknown = set(args.tc) - {tc["id"] for tc in testcases}
        if unknown:
            raise SystemExit(f"없는 TC입니다: {', '.join(sorted(unknown))}")
        testcases = [tc for tc in testcases if tc["id"] in args.tc]

    generator = make_generator(args.provider, args.model, args.ollama_url)
    folder = run_testcases(testcases, generator, args.testset, args.output, print_result)

    if generator.name == "mock":
        print("\n[Mock 모드] 미리 써 둔 코드의 결과이며 LLM 성능이 아닙니다.")
    metrics = load_run(folder)["metrics"]
    print(f"버그 발견율 {format_ratio(metrics['bug_detection'])}, "
          f"오신고율 {format_ratio(metrics['false_alarm'])}, "
          f"생성 성공률 {format_ratio(metrics['generation_success'])}")
    print(f"리포트: {folder / 'report.md'}")


if __name__ == "__main__":
    main()
