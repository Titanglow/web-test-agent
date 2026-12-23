import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from agent.generators import (
    GenerationError,
    MockGenerator,
    OllamaGenerator,
    extract_code,
    list_ollama_models,
)
from agent.models import Outcome, RunResult, TestCase
from agent.pipeline import TESTCASE_DIR, TESTSETS, load_testcases
from agent.prompts import RULES, explanation_prompt, generation_prompt

TC = TestCase("TC-X", "제목", "사전", ("첫 단계",), '"결과"가 보인다.')


@pytest.fixture
def ollama():
    """받은 요청을 기록하고 정해 둔 답을 보내는 가짜 Ollama 서버."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            self.server.requests.append((self.path, json.loads(self.rfile.read(length))))
            status, body = self.server.reply
            if self.path == "/api/show" and status == 200:
                body = {"capabilities": self.server.capabilities}
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            self.server.requests.append((self.path, None))
            status, body = self.server.reply
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    server.capabilities = ["completion"]
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_ollama_returns_only_the_code(ollama):
    ollama.reply = 200, {"message": {"content": "설명\n```python\nx = 1\n```\n끝"}}
    assert OllamaGenerator("m", ollama.url, "안내").generate(TC, "", []) == "x = 1\n"
    path, body = ollama.requests[1]
    assert path == "/api/chat"
    assert "think" not in body
    assert body["model"] == "m" and body["stream"] is False
    assert "첫 단계" in body["messages"][1]["content"]


def test_thinking_is_turned_off_for_models_that_can_think(ollama):
    ollama.capabilities = ["completion", "thinking"]
    ollama.reply = 200, {"message": {"content": "x = 1"}}
    generator = OllamaGenerator("m", ollama.url, "")
    generator.generate(TC, "", [])
    generator.generate(TC, "", [])
    assert [path for path, _ in ollama.requests] == ["/api/show", "/api/chat", "/api/chat"]
    assert all(body["think"] is False for path, body in ollama.requests if path == "/api/chat")


def test_empty_reply_says_why(ollama):
    ollama.reply = 200, {"message": {"content": "", "thinking": "음" * 5}, "done_reason": "length"}
    with pytest.raises(GenerationError, match="length.*5"):
        OllamaGenerator("m", ollama.url, "").generate(TC, "", [])


@pytest.mark.parametrize(
    "reply", [(404, {"error": "model not found"}), (200, {}), (200, {"message": {"content": " "}})]
)
def test_ollama_problems_are_generation_errors(ollama, reply):
    ollama.reply = reply
    with pytest.raises(GenerationError):
        OllamaGenerator("m", ollama.url, "").generate(TC, "", [])


def test_ollama_not_running():
    with pytest.raises(GenerationError):
        OllamaGenerator("m", "http://127.0.0.1:1", "").generate(TC, "", [])


def test_list_ollama_models(ollama):
    ollama.reply = 200, {"models": [{"name": "b:3b"}, {"name": "a:14b"}]}
    assert list_ollama_models(ollama.url) == ["a:14b", "b:3b"]
    assert ollama.requests == [("/api/tags", None)]


def test_list_ollama_models_when_not_running():
    with pytest.raises(GenerationError):
        list_ollama_models("http://127.0.0.1:1")


def test_mock_without_code():
    with pytest.raises(GenerationError):
        MockGenerator().generate(TC, "", [])


def test_extract_code_without_block():
    assert extract_code("x = 1") == "x = 1\n"


def test_retry_prompt_has_previous_code_and_problems():
    prompt = generation_prompt(TC, "안내", "old_code()", ["assert가 없다"])
    assert "old_code()" in prompt and "assert가 없다" in prompt


def test_explanation_prompt_has_the_error_and_the_page_guide():
    prompt = explanation_prompt(TC, "안내문", "some_code()", RunResult(Outcome.FAIL, "오류문"))
    assert all(text in prompt for text in ("안내문", "some_code()", "오류문", "FAIL"))


def test_prompt_material_does_not_leak_answers():
    """공통 자료에 버그 정보나 TC의 기대 문구가 있으면 측정이 무의미해진다."""
    guide = (TESTCASE_DIR / "page_guide.md").read_text(encoding="utf-8")
    shared = guide + RULES
    assert "BUG" not in shared
    for tc in [tc for testset in TESTSETS for tc in load_testcases(testset)]:
        for expected in re.findall(r'"([^"]+)"', tc["expected"]):
            assert expected not in shared
