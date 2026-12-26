"""CLI와 대시보드가 함께 쓰는 실행 과정."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import yaml

from library_app import ALL_BUGS

from .generators import Generator, MockGenerator, OllamaGenerator
from .graph import build_graph
from .metrics import BUGGY, NORMAL, compute_metrics
from .models import TestCaseResult
from .report import save_report

ROOT = Path(__file__).parent.parent
TESTCASE_DIR = ROOT / "testcases"
REPORT_DIR = ROOT / "reports"

# holdout은 v2, holdout2는 v3를 만들 때 보지 않은 검증용 TC다. 묶음끼리는 섞어서 채점하지 않는다.
TESTSETS = ("library", "holdout", "holdout2")
PROVIDERS = ("mock", "ollama")
DEFAULT_PROVIDER = os.environ.get("AGENT_PROVIDER", "mock")
DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "qwen2.5-coder:3b")
DEFAULT_OLLAMA_URL = os.environ.get("AGENT_OLLAMA_URL", "http://127.0.0.1:11434")


def _load_yaml(name: str) -> list[dict]:
    return yaml.safe_load((TESTCASE_DIR / name).read_text(encoding="utf-8"))


def load_testcases(testset: str = "library") -> list[dict]:
    return _load_yaml(f"{testset}.yaml")


def load_answer_key(testset: str = "library") -> dict[str, str]:
    """버그 ID -> 그 버그를 잡아야 하는 TC ID"""
    return {row["bug"]: row["caught_by"] for row in _load_yaml(f"{testset}_answer_key.yaml")}


def load_page_guide() -> str:
    return (TESTCASE_DIR / "page_guide.md").read_text(encoding="utf-8")


def make_generator(provider: str, model: str, ollama_url: str) -> Generator:
    if provider == "mock":
        return MockGenerator()
    if provider == "ollama":
        return OllamaGenerator(model, ollama_url, load_page_guide())
    raise ValueError(f"모르는 실행 모드입니다: {provider}")


def run_testcases(
    testcases: list[dict],
    generator: Generator,
    testset: str = "library",
    output: Path = REPORT_DIR,
    on_result: Callable[[TestCaseResult], None] = lambda result: None,
) -> Path:
    """TC를 차례로 실행하고 리포트를 저장한 폴더를 돌려준다."""
    created_at = datetime.now()
    started = time.monotonic()
    versions = {NORMAL: frozenset(), BUGGY: ALL_BUGS}
    graph = build_graph(generator, versions, page_guide=load_page_guide())
    results = []
    for raw in testcases:
        result = graph.invoke({"raw": raw})["result"]
        results.append(result)
        on_result(result)

    # 정답표는 채점에만 쓴다. 생성기에는 넘기지 않는다.
    selected = {tc["id"] for tc in testcases}
    caught_by = {
        bug: tc_id for bug, tc_id in load_answer_key(testset).items() if tc_id in selected
    }
    folder = output / created_at.strftime("%Y%m%d-%H%M%S-%f")
    save_report(
        folder,
        results,
        compute_metrics(results, caught_by),
        generator.name,
        testset,
        created_at,
        time.monotonic() - started,
    )
    return folder
