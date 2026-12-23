"""python -m agent [--provider mock|ollama] [--model 이름] [--tc TC-01 ...]"""

from __future__ import annotations

import argparse
import os
from datetime import datetime
from pathlib import Path

import yaml

from library_app import ALL_BUGS

from .generators import Generator, MockGenerator, OllamaGenerator
from .graph import build_graph
from .metrics import BUGGY, NORMAL, compute_metrics
from .report import save_report

ROOT = Path(__file__).parent.parent
TESTCASE_DIR = ROOT / "testcases"


def load_yaml(name: str) -> list[dict]:
    return yaml.safe_load((TESTCASE_DIR / name).read_text(encoding="utf-8"))


def make_generator(args: argparse.Namespace) -> Generator:
    if args.provider == "mock":
        return MockGenerator()
    page_guide = (TESTCASE_DIR / "page_guide.md").read_text(encoding="utf-8")
    return OllamaGenerator(args.model, args.ollama_url, page_guide)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    env = os.environ
    parser = argparse.ArgumentParser(description="자연어 TC로 웹 테스트를 만들고 실행한다")
    parser.add_argument(
        "--provider", choices=["mock", "ollama"], default=env.get("AGENT_PROVIDER", "mock")
    )
    parser.add_argument("--model", default=env.get("AGENT_MODEL", "qwen2.5-coder:3b"))
    parser.add_argument(
        "--ollama-url", default=env.get("AGENT_OLLAMA_URL", "http://127.0.0.1:11434")
    )
    parser.add_argument("--tc", nargs="+", metavar="ID", help="일부 TC만 실행")
    parser.add_argument("--output", type=Path, default=ROOT / "reports")
    args = parser.parse_args(argv)
    if args.provider not in ("mock", "ollama"):  # 환경변수 기본값은 choices 검사를 받지 않는다.
        parser.error(f"AGENT_PROVIDER 값이 잘못되었습니다: {args.provider}")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    testcases = load_yaml("library.yaml")
    if args.tc:
        unknown = set(args.tc) - {tc["id"] for tc in testcases}
        if unknown:
            raise SystemExit(f"없는 TC입니다: {', '.join(sorted(unknown))}")
        testcases = [tc for tc in testcases if tc["id"] in args.tc]

    generator = make_generator(args)
    graph = build_graph(generator, {NORMAL: frozenset(), BUGGY: ALL_BUGS})
    results = []
    for raw in testcases:
        result = graph.invoke({"raw": raw})["result"]
        results.append(result)
        outcomes = ", ".join(f"{name} {run.outcome.value}" for name, run in result.runs.items())
        print(f"{result.testcase.id} {result.testcase.title}: {outcomes}", flush=True)

    # 정답표는 채점에만 쓴다. 생성기에는 넘기지 않는다.
    selected = {tc["id"] for tc in testcases}
    caught_by = {
        row["bug"]: row["caught_by"]
        for row in load_yaml("answer_key.yaml")
        if row["caught_by"] in selected
    }
    metrics = compute_metrics(results, caught_by)
    folder = args.output / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    report_path = save_report(folder, results, metrics, generator.name)

    if generator.name == "mock":
        print("\n[Mock 모드] 미리 써 둔 코드의 결과이며 LLM 성능이 아닙니다.")
    print(f"버그 발견율 {metrics.bug_detection}, 오신고율 {metrics.false_alarm}, "
          f"생성 성공률 {metrics.generation_success}")
    print(f"리포트: {report_path}")


if __name__ == "__main__":
    main()
