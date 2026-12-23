import pytest

from agent.generators import GenerationError
from agent.graph import build_graph
from agent.models import Outcome, RunResult

RAW = {"id": "TC-X", "title": "t", "precondition": "p", "steps": ["s"], "expected": '"문구" 표시'}
GOOD = (
    "from playwright.sync_api import expect\n\ndef run(page, base_url):\n"
    '    expect(page.locator("p")).to_have_text("문구")\n'
)
BAD = "def run(page, base_url):\n    page.reload()\n"


class ScriptedGenerator:
    name = "scripted"

    def __init__(self, *replies, explanation="이유"):
        self.replies = list(replies)
        self.explanation = explanation
        self.calls = []

    def generate(self, tc, previous_code, problems):
        self.calls.append((previous_code, problems))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def explain(self, tc, code, result):
        if isinstance(self.explanation, Exception):
            raise self.explanation
        return self.explanation


def invoke(generator, outcome=Outcome.PASS):
    executed = []

    def execute(code, bugs):
        executed.append(code)
        return RunResult(outcome, "" if outcome is Outcome.PASS else "오류")

    graph = build_graph(generator, {"v": frozenset()}, execute)
    return graph.invoke({"raw": RAW})["result"], executed


def test_good_code_runs_once():
    result, executed = invoke(ScriptedGenerator(GOOD))
    assert (result.attempts, result.runs["v"].outcome, executed) == (1, Outcome.PASS, [GOOD])


def test_rejected_code_is_regenerated_with_feedback():
    generator = ScriptedGenerator(BAD, GOOD)
    result, executed = invoke(generator)
    assert result.attempts == 2 and result.generated and result.first_problems
    assert generator.calls[1] == (BAD, result.first_problems)
    assert executed == [GOOD]


def test_only_one_regeneration_and_bad_code_never_runs():
    result, executed = invoke(ScriptedGenerator(BAD, BAD, GOOD))
    assert result.attempts == 2 and not result.generated
    assert result.runs["v"].outcome is Outcome.GENERATION_FAILED
    assert executed == []


@pytest.mark.parametrize("replies", [[GenerationError("꺼짐")], [BAD, GenerationError("꺼짐")]])
def test_generator_failure_is_reported(replies):
    result, executed = invoke(ScriptedGenerator(*replies))
    assert result.runs["v"].outcome is Outcome.GENERATION_FAILED
    assert result.runs["v"].detail == "꺼짐"
    assert not result.generated and executed == []


@pytest.mark.parametrize("explanation", ["사실은 PASS입니다", GenerationError("꺼짐")])
def test_explanation_never_changes_outcome(explanation):
    result, _ = invoke(ScriptedGenerator(GOOD, explanation=explanation), Outcome.FAIL)
    assert result.runs["v"].outcome is Outcome.FAIL
    assert result.runs["v"].explanation


def test_incomplete_testcase_is_rejected():
    graph = build_graph(ScriptedGenerator(GOOD), {"v": frozenset()})
    with pytest.raises(ValueError, match="expected"):
        graph.invoke({"raw": {**RAW, "expected": ""}})
