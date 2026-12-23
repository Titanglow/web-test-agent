import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from agent.generators import (
    GenerationError,
    MockGenerator,
    OllamaGenerator,
    extract_code,
    list_ollama_models,
)
from agent.models import TestCase
from agent.prompts import generation_prompt

TC = TestCase("TC-X", "제목", "사전", ("첫 단계",), '"결과"가 보인다.')


@pytest.fixture
def ollama():
    """받은 요청을 기록하고 정해 둔 답을 보내는 가짜 Ollama 서버."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            self.server.requests.append((self.path, json.loads(self.rfile.read(length))))
            status, body = self.server.reply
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
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_ollama_returns_only_the_code(ollama):
    ollama.reply = 200, {"message": {"content": "설명\n```python\nx = 1\n```\n끝"}}
    assert OllamaGenerator("m", ollama.url, "안내").generate(TC, "", []) == "x = 1\n"
    path, body = ollama.requests[0]
    assert path == "/api/chat"
    assert body["model"] == "m" and body["stream"] is False
    assert "첫 단계" in body["messages"][1]["content"]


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


def test_prompt_material_does_not_leak_bugs():
    guide = Path(__file__).parent.parent / "testcases" / "page_guide.md"
    assert "BUG" not in guide.read_text(encoding="utf-8")
