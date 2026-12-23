"""테스트 코드를 만드는 쪽. Mock과 Ollama를 설정으로 바꿔 쓴다."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Protocol

from .models import RunResult, TestCase
from .prompts import SYSTEM, explanation_prompt, generation_prompt

MOCK_CODE_DIR = Path(__file__).parent / "mock_codes"


class GenerationError(Exception):
    """코드를 받아 오지 못했다."""


class Generator(Protocol):
    name: str

    def generate(self, tc: TestCase, previous_code: str, problems: list[str]) -> str: ...

    def explain(self, tc: TestCase, code: str, result: RunResult) -> str: ...


class MockGenerator:
    """LLM 없이 미리 써 둔 코드를 돌려준다. 파이프라인 확인용이며 LLM 성능과 무관하다."""

    name = "mock"

    def generate(self, tc: TestCase, previous_code: str, problems: list[str]) -> str:
        path = MOCK_CODE_DIR / f"{tc.id}.py"
        if not re.fullmatch(r"[\w-]+", tc.id) or not path.is_file():
            raise GenerationError(f"{tc.id}용 Mock 코드가 없습니다.")
        return path.read_text(encoding="utf-8")

    def explain(self, tc: TestCase, code: str, result: RunResult) -> str:
        return "(Mock 모드는 원인 설명을 만들지 않습니다.)"


class OllamaGenerator:
    def __init__(self, model: str, url: str, page_guide: str, timeout: float = 300):
        self.name = f"ollama:{model}"
        self._model = model
        self._endpoint = f"{url.rstrip('/')}/api/chat"
        self._page_guide = page_guide
        self._timeout = timeout
        # 회사 프록시 설정이 로컬 Ollama 호출을 가로채지 않게 한다.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def generate(self, tc: TestCase, previous_code: str, problems: list[str]) -> str:
        reply = self._chat(generation_prompt(tc, self._page_guide, previous_code, problems))
        return extract_code(reply)

    def explain(self, tc: TestCase, code: str, result: RunResult) -> str:
        return self._chat(explanation_prompt(tc, self._page_guide, code, result)).strip()

    def _chat(self, prompt: str) -> str:
        body = {
            "model": self._model,
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": prompt},
            ],
            "options": {"temperature": 0, "seed": 0, "num_ctx": 8192},
        }
        request = urllib.request.Request(
            self._endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                content = json.load(response)["message"]["content"]
        except urllib.error.HTTPError as error:
            message = error.read().decode("utf-8", "replace")[:300]
            raise GenerationError(f"Ollama 오류 {error.code}: {message}") from error
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise GenerationError(f"Ollama 호출 실패: {error}") from error
        if not isinstance(content, str) or not content.strip():
            raise GenerationError("Ollama가 빈 답을 보냈습니다.")
        return content


def list_ollama_models(url: str, timeout: float = 3) -> list[str]:
    """설치된 모델 이름을 돌려준다. Ollama가 꺼져 있으면 GenerationError를 낸다."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{url.rstrip('/')}/api/tags", timeout=timeout) as response:
            return sorted(model["name"] for model in json.load(response)["models"])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise GenerationError(f"Ollama에 연결하지 못했습니다: {error}") from error


def extract_code(reply: str) -> str:
    """답변에서 첫 코드 블록을 꺼낸다. 블록이 없으면 답변 전체를 코드로 본다."""
    match = re.search(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", reply, re.DOTALL | re.IGNORECASE)
    return (match.group(1) if match else reply).strip() + "\n"
