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

PROVIDERS = ("mock", "ollama")
DEFAULT_PROVIDER = os.environ.get("AGENT_PROVIDER", "mock")
DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "qwen2.5-coder:3b")
DEFAULT_OLLAMA_URL = os.environ.get("AGENT_OLLAMA_URL", "http://127.0.0.1:11434")


def _load_yaml(name: str) -> list[dict]:
    return yaml.safe_load((TESTCASE_DIR / name).read_text(encoding="utf-8"))


def load_testcases() -> list[dict]:
    return _load_yaml("library.yaml")


def make_generator(provider: str, model: str, ollama_url: str) -> Generator:
    if provider == "mock":
        return MockGenerator()
    if provider == "ollama":
        page_guide = (TESTCASE_DIR / "page_guide.md").read_text(encoding="utf-8")
        return OllamaGenerator(model, ollama_url, page_guide)
    raise ValueError(f"모르는 실행 모드입니다: {provider}")


def run_testcases(
    testcases: list[dict],
    generator: Generator,
    output: Path = REPORT_DIR,
    on_result: Callable[[TestCaseResult], None] = lambda result: None,
) -> Path:
    """TC를 차례로 실행하고 리포트를 저장한 폴더를 돌려준다."""
    created_at = datetime.now()
    started = time.monotonic()
    graph = build_graph(generator, {NORMAL: frozenset(), BUGGY: ALL_BUGS})
    results = []
    for raw in testcases:
        result = graph.invoke({"raw": raw})["result"]
        results.append(result)
        on_result(result)

    # 정답표는 채점에만 쓴다. 생성기에는 넘기지 않는다.
    selected = {tc["id"] for tc in testcases}
    caught_by = {
        row["bug"]: row["caught_by"]
        for row in _load_yaml("answer_key.yaml")
        if row["caught_by"] in selected
    }
    folder = output / created_at.strftime("%Y%m%d-%H%M%S-%f")
    save_report(
        folder,
        results,
        compute_metrics(results, caught_by),
        generator.name,
        created_at,
        time.monotonic() - started,
    )
    return folder
