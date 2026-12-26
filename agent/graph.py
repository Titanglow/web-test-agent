"""TC 읽기 -> 코드 생성 -> 코드 검사 -> 실행 -> (실행 오류면 한 번 다시 쓰기) -> 결과 정리."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from library_app import Bug

from .checker import check_code, dropped_values
from .executor import execute_on_app
from .generators import GenerationError, Generator
from .models import Outcome, RunResult, TestCase, TestCaseResult
from .prompts import execution_problems

MAX_ATTEMPTS = 2  # 첫 생성 + 재생성 1회. 실행 오류로 다시 쓰는 1회는 따로 센다.

Execute = Callable[[str, frozenset[Bug]], RunResult]


class State(TypedDict, total=False):
    raw: dict
    testcase: TestCase
    code: str
    attempts: int
    problems: list[str]
    first_problems: list[str]
    first_error: str
    executed_code: str
    generation_error: str
    runs: dict[str, RunResult]
    result: TestCaseResult


def build_graph(
    generator: Generator,
    app_versions: Mapping[str, frozenset[Bug]],
    execute: Execute = execute_on_app,
    page_guide: str = "",
):
    """app_versions의 첫 번째는 기준이 되는 정상 버전이다. page_guide는 코드 검사에만 쓴다.

    코드를 다시 쓰게 하는 것은 정상 버전의 실행 오류뿐이다. FAIL이나 버그 버전의 오류를 돌려주면
    LLM이 앱의 결과에 맞춰 테스트를 고칠 수 있다.
    """
    baseline = next(iter(app_versions))

    def read_testcase(state: State) -> State:
        return {
            "testcase": TestCase.from_dict(state["raw"]),
            "code": "",
            "attempts": 0,
            "problems": [],
            "first_problems": [],
            "first_error": "",
            "executed_code": "",
            "generation_error": "",
            "runs": {},
        }

    def generate_code(state: State) -> State:
        attempts = state["attempts"] + 1
        try:
            code = generator.generate(state["testcase"], state["code"], state["problems"])
        except GenerationError as error:
            if state["first_error"]:
                return {"attempts": attempts, "problems": []}  # 이미 실행한 코드의 결과를 쓴다.
            return {"attempts": attempts, "generation_error": str(error)}
        return {"attempts": attempts, "code": code}

    def check(state: State) -> State:
        problems = check_code(state["code"], state["testcase"], page_guide)
        if state["first_error"]:
            executed = state["executed_code"]
            if problems or dropped_values(executed, state["code"], state["testcase"]):
                return {"code": executed, "problems": []}  # 다시 쓴 코드를 버린다.
        update: State = {"problems": problems}
        if state["attempts"] == 1:
            update["first_problems"] = problems
        return update

    def execute_code(state: State) -> State:
        runs = {name: execute(state["code"], bugs) for name, bugs in app_versions.items()}
        return {"runs": runs, "executed_code": state["code"]}

    def prepare_rewrite(state: State) -> State:
        error = state["runs"][baseline].detail
        return {"first_error": error, "problems": execution_problems(error)}

    def summarize(state: State) -> State:
        runs = state["runs"]
        problems = state["problems"]
        if state["generation_error"]:
            problems = [state["generation_error"]]
        if problems:
            detail = "\n".join(problems)
            runs = {name: RunResult(Outcome.GENERATION_FAILED, detail) for name in app_versions}

        for run in runs.values():
            # 설명은 참고용이다. PASS/FAIL은 여기서 바꾸지 않는다.
            if run.outcome in (Outcome.FAIL, Outcome.EXECUTION_ERROR):
                try:
                    run.explanation = generator.explain(state["testcase"], state["code"], run)
                except GenerationError as error:
                    run.explanation = f"(설명 생성 실패: {error})"

        return {
            "result": TestCaseResult(
                testcase=state["testcase"],
                code=state["code"],
                attempts=state["attempts"],
                problems=problems,
                first_problems=state["first_problems"],
                first_error=state["first_error"],
                runs=runs,
            )
        }

    def after_generate(state: State) -> str:
        return "summarize" if state["generation_error"] else "check"

    def after_check(state: State) -> str:
        if state["first_error"] and state["code"] == state["executed_code"]:
            return "summarize"  # 다시 쓴 코드가 없거나 이전과 같다.
        if not state["problems"]:
            return "execute"
        return "generate" if state["attempts"] < MAX_ATTEMPTS else "summarize"

    def after_execute(state: State) -> str:
        failed = state["runs"][baseline].outcome is Outcome.EXECUTION_ERROR
        return "rewrite" if failed and not state["first_error"] else "summarize"

    graph = StateGraph(State)
    graph.add_node("read", read_testcase)
    graph.add_node("generate", generate_code)
    graph.add_node("check", check)
    graph.add_node("execute", execute_code)
    graph.add_node("rewrite", prepare_rewrite)
    graph.add_node("summarize", summarize)
    graph.add_edge(START, "read")
    graph.add_edge("read", "generate")
    graph.add_conditional_edges("generate", after_generate, ["check", "summarize"])
    graph.add_conditional_edges("check", after_check, ["execute", "generate", "summarize"])
    graph.add_conditional_edges("execute", after_execute, ["rewrite", "summarize"])
    graph.add_edge("rewrite", "generate")
    graph.add_edge("summarize", END)
    return graph.compile()
