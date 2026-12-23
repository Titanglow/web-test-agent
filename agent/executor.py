"""생성된 코드를 별도 프로세스에서 실행하고 결과를 분류한다."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path

from library_app import Bug
from library_app.server import running_app

from .models import Outcome, RunResult

PROJECT_ROOT = Path(__file__).parent.parent
PROCESS_TIMEOUT_SEC = 60


def execute_on_app(code: str, bugs: Iterable[Bug], timeout: float = PROCESS_TIMEOUT_SEC) -> RunResult:
    """새로 띄운 앱에 코드를 실행한다. 대출 상태가 다른 TC와 섞이지 않는다."""
    with running_app(bugs) as base_url:
        return execute_at(code, base_url, timeout)


def execute_at(code: str, base_url: str, timeout: float = PROCESS_TIMEOUT_SEC) -> RunResult:
    with tempfile.TemporaryDirectory() as folder:
        code_path = Path(folder, "generated_test.py")
        result_path = Path(folder, "result.json")
        code_path.write_text(code, encoding="utf-8")
        try:
            process = subprocess.run(
                [sys.executable, "-m", "agent.runner", str(code_path), base_url, str(result_path)],
                cwd=PROJECT_ROOT,
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return RunResult(Outcome.EXECUTION_ERROR, f"{timeout:g}초 안에 끝나지 않아 중단했습니다.")

        if not result_path.is_file():
            stderr = process.stderr.decode("utf-8", "replace").strip()
            return RunResult(Outcome.EXECUTION_ERROR, f"실행 프로세스가 비정상 종료: {stderr[-1000:]}")
        result = json.loads(result_path.read_text(encoding="utf-8"))
        return RunResult(Outcome(result["outcome"]), result["detail"])
