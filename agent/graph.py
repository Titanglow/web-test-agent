"""TC 읽기 -> 코드 생성 -> 코드 검사 -> 실행 -> 결과 정리."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from library_app import Bug

from .checker import check_code
from .executor import execute_on_app
from .generators import GenerationError, Generator
from .models import Outcome, RunResult, TestCase, TestCaseResult

MAX_ATTEMPTS = 2  # 첫 생성 + 재생성 1회

Execute = Callable[[str, frozenset[Bug]], RunResult]


class State(TypedDict, total=False):
    raw: dict
    testcase: TestCase
    code: str
    attempts: int
    problems: list[str]
    first_problems: list[str]
    generation_error: str
    runs: dict[str, RunResult]
    result: TestCaseResult


def build_graph(
    generator: Generator,
    app_versions: Mapping[str, frozenset[Bug]],
    execute: Execute = execute_on_app,
):
    def read_testcase(state: State) -> State:
        return {
            "testcase": TestCase.from_dict(state["raw"]),
            "code": "",
            "attempts": 0,
            "problems": [],
            "first_problems": [],
            "generation_error": "",
            "runs": {},
        }

    def generate_code(state: State) -> State:
        attempts = state["attempts"] + 1
        try:
            code = generator.generate(state["testcase"], state["code"], state["problems"])
        except GenerationError as error:
            return {"attempts": attempts, "generation_error": str(error)}
        return {"attempts": attempts, "code": code}

    def check(state: State) -> State:
        problems = check_code(state["code"], state["testcase"])
        update: State = {"problems": problems}
        if state["attempts"] == 1:
            update["first_problems"] = problems
        return update

    def execute_code(state: State) -> State:
        return {"runs": {name: execute(state["code"], bugs) for name, bugs in app_versions.items()}}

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
                runs=runs,
            )
        }

    def after_generate(state: State) -> str:
        return "summarize" if state["generation_error"] else "check"

    def after_check(state: State) -> str:
        if not state["problems"]:
            return "execute"
        return "generate" if state["attempts"] < MAX_ATTEMPTS else "summarize"

    graph = StateGraph(State)
    graph.add_node("read", read_testcase)
    graph.add_node("generate", generate_code)
    graph.add_node("check", check)
    graph.add_node("execute", execute_code)
    graph.add_node("summarize", summarize)
    graph.add_edge(START, "read")
    graph.add_edge("read", "generate")
    graph.add_conditional_edges("generate", after_generate, ["check", "summarize"])
    graph.add_conditional_edges("check", after_check, ["execute", "generate", "summarize"])
    graph.add_edge("execute", "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()
