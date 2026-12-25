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


STEPS = {**RAW, "steps": ["시작 시간을 '08:00'으로 고른다."]}


def rewritable(line):
    return (
        "from playwright.sync_api import expect\n\ndef run(page, base_url):\n"
        f'    {line}\n    expect(page.locator("p")).to_have_text("문구")\n'
    )


BROKEN = rewritable('page.get_by_label("없는 칸").select_option(label="08:00")')
FIXED = rewritable('page.get_by_label("시작").select_option(label="08:00")')


def invoke_versions(generator, outcomes):
    """outcomes: (코드, 앱 버전) -> 결과. 적지 않은 것은 PASS다."""
    executed = []

    def execute(code, version):
        executed.append((code, version))
        outcome = outcomes.get((code, version), Outcome.PASS)
        return RunResult(outcome, "" if outcome is Outcome.PASS else f"{version} 오류")

    graph = build_graph(generator, {"정상": "정상", "버그": "버그"}, execute)
    return graph.invoke({"raw": STEPS})["result"], executed


def outcomes_of(result):
    return [run.outcome for run in result.runs.values()]


ERROR = Outcome.EXECUTION_ERROR


def test_execution_error_is_sent_back_once_and_new_code_is_run():
    generator = ScriptedGenerator(BROKEN, FIXED)
    result, executed = invoke_versions(generator, {(BROKEN, "정상"): ERROR, (BROKEN, "버그"): ERROR})
    previous, problems = generator.calls[1]
    assert previous == BROKEN and "정상 오류" in problems[0]
    assert outcomes_of(result) == [Outcome.PASS, Outcome.PASS]
    assert (result.code, result.attempts, result.first_error) == (FIXED, 2, "정상 오류")
    assert [code for code, _ in executed] == [BROKEN, BROKEN, FIXED, FIXED]


def test_second_execution_error_is_final():
    generator = ScriptedGenerator(BROKEN, FIXED, GOOD)
    result, _ = invoke_versions(generator, {(BROKEN, "정상"): ERROR, (FIXED, "정상"): ERROR})
    assert len(generator.calls) == 2
    assert outcomes_of(result)[0] is ERROR and result.code == FIXED


@pytest.mark.parametrize(
    "outcomes",
    [{(BROKEN, "버그"): ERROR}, {(BROKEN, "정상"): Outcome.FAIL}, {(BROKEN, "버그"): Outcome.FAIL}],
)
def test_app_results_are_never_sent_back(outcomes):
    """버그 버전의 오류나 FAIL을 알려 주면 LLM이 앱에 맞춰 테스트를 고칠 수 있다."""
    generator = ScriptedGenerator(BROKEN, FIXED)
    result, _ = invoke_versions(generator, outcomes)
    assert len(generator.calls) == 1 and not result.first_error


@pytest.mark.parametrize(
    "reply",
    [BAD, BROKEN, FIXED.replace("08:00", "09:00"), GenerationError("꺼짐")],
    ids=["검사 실패", "같은 코드", "TC 값 변경", "호출 실패"],
)
def test_unusable_rewrite_keeps_the_first_result(reply):
    result, executed = invoke_versions(
        ScriptedGenerator(BROKEN, reply), {(BROKEN, "정상"): ERROR, (BROKEN, "버그"): ERROR}
    )
    assert outcomes_of(result) == [ERROR, ERROR]
    assert result.code == BROKEN and result.generated and result.first_error
    assert len(executed) == 2


def test_rewrite_is_separate_from_regeneration():
    generator = ScriptedGenerator(BAD, BROKEN, FIXED)
    result, _ = invoke_versions(generator, {(BROKEN, "정상"): ERROR})
    assert result.attempts == 3 and result.first_problems and result.code == FIXED
