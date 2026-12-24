"""Streamlit 대시보드. streamlit run dashboard.py"""

from __future__ import annotations

import os
from pathlib import Path

import streamlit as st

from agent.generators import GenerationError, list_ollama_models
from agent.metrics import BUGGY, NORMAL
from agent.models import Outcome
from agent.pipeline import (
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_URL,
    DEFAULT_PROVIDER,
    PROVIDERS,
    REPORT_DIR,
    TESTSETS,
    load_testcases,
    make_generator,
    run_testcases,
)
from agent.report import format_ratio, load_runs

OUTPUT_DIR = Path(os.environ.get("AGENT_REPORT_DIR", REPORT_DIR))
PROVIDER_LABELS = {"mock": "Mock (LLM 없이)", "ollama": "Ollama (로컬 LLM)"}
TESTSET_LABELS = {
    "library": "기본 TC 10개",
    "holdout": "검증 1차 TC 5개",
    "holdout2": "검증 2차 TC 5개",
}
OUTCOME_ICONS = {
    Outcome.PASS.value: "🟢",
    Outcome.FAIL.value: "🔴",
    Outcome.EXECUTION_ERROR.value: "🟠",
    Outcome.GENERATION_FAILED.value: "⚪",
}
METRIC_LABELS = {
    "bug_detection": "버그 발견율",
    "false_alarm": "오신고율",
    "generation_success": "코드 생성 성공률",
    "execution_errors": "실행 오류",
}


def outcome_label(outcome: str) -> str:
    return f"{OUTCOME_ICONS[outcome]} {outcome}"


def run_label(run: dict) -> str:
    when = run["created_at"].replace("T", " ")
    return f"{when} · {run['generator']} · {testset_label(run)} 중 {len(run['results'])}개"


def testset_label(run: dict) -> str:
    # 묶음을 저장하기 전의 결과는 모두 기본 TC로 실행한 것이다.
    return TESTSET_LABELS[run.get("testset", "library")]


def choose_model() -> tuple[str, str]:
    """설치된 모델 중에서 고른다. 고를 수 없으면 빈 이름을 돌려준다."""
    url = st.text_input("Ollama 주소", DEFAULT_OLLAMA_URL)
    try:
        models = list_ollama_models(url)
    except GenerationError as error:
        st.error(f"{error}\n\nOllama를 켠 뒤 다시 시도해 주세요.")
        return "", url
    if not models:
        st.warning(f"설치된 모델이 없습니다. 먼저 `ollama pull {DEFAULT_MODEL}`을 실행해 주세요.")
        return "", url
    default = models.index(DEFAULT_MODEL) if DEFAULT_MODEL in models else 0
    return st.selectbox("모델", models, index=default), url


def run_selected(
    testcases: list[dict], testset: str, provider: str, model: str, url: str
) -> None:
    progress = st.progress(0.0, f"0/{len(testcases)} 실행 중")
    done = 0

    def show_progress(result) -> None:
        nonlocal done
        done += 1
        progress.progress(done / len(testcases), f"{done}/{len(testcases)} {result.testcase.title}")

    generator = make_generator(provider, model, url)
    folder = run_testcases(testcases, generator, testset, OUTPUT_DIR, show_progress)
    progress.empty()
    st.session_state["selected_run"] = folder.name


def show_run(name: str, run: dict) -> None:
    if run["generator"] == "mock":
        st.info("Mock 모드 결과입니다. 사람이 써 둔 코드를 실행했으므로 LLM 성능 수치가 아닙니다.")

    for column, (key, label) in zip(st.columns(len(METRIC_LABELS)), METRIC_LABELS.items()):
        ratio = run["metrics"][key]
        column.metric(label, f"{ratio['count']}/{ratio['total']}" if ratio["total"] else "-")

    st.dataframe(
        [
            {
                "TC": result["testcase"]["id"],
                "제목": result["testcase"]["title"],
                NORMAL: outcome_label(result["runs"][NORMAL]["outcome"]),
                BUGGY: outcome_label(result["runs"][BUGGY]["outcome"]),
                "생성 시도": result["attempts"],
            }
            for result in run["results"]
        ],
        hide_index=True,
    )

    report = OUTPUT_DIR / name / "report.md"
    if report.is_file():
        st.download_button("리포트 내려받기", report.read_bytes(), f"report-{name}.md", "text/markdown")

    st.subheader("TC 자세히 보기")
    by_id = {result["testcase"]["id"]: result for result in run["results"]}
    tc_id = st.selectbox(
        "TC", by_id, format_func=lambda key: f"{key} {by_id[key]['testcase']['title']}"
    )
    show_testcase(by_id[tc_id])


def show_testcase(result: dict) -> None:
    tc = result["testcase"]
    steps = "\n".join(f"{number}. {step}" for number, step in enumerate(tc["steps"], 1))
    st.markdown(f"**사전조건** {tc['precondition']}\n\n{steps}\n\n**기대결과** {tc['expected']}")

    for column, version in zip(st.columns(2), (NORMAL, BUGGY)):
        run = result["runs"][version]
        with column:
            st.markdown(f"**{version}** {outcome_label(run['outcome'])}")
            if run["detail"]:
                is_long = run["detail"].count("\n") > 10
                st.code(run["detail"], language=None, height=260 if is_long else "content")
            if run["explanation"]:
                st.caption("LLM의 원인 설명 (참고용, 결과를 바꾸지 않음)")
                st.text(run["explanation"])

    if result["first_problems"]:
        st.warning("첫 코드가 검사를 통과하지 못해 다시 만들었습니다.")
        st.text("\n".join(result["first_problems"]))
    if result.get("first_error"):  # 이 항목을 저장하기 전의 결과에는 없다.
        st.warning("정상 버전에서 실행 오류가 나서 코드를 한 번 다시 쓰게 했습니다.")
        st.code(result["first_error"], language=None)
    with st.expander("생성된 코드"):
        st.code(result["code"] or "(코드 없음)", language="python")


def show_comparison(runs: dict[str, dict]) -> None:
    st.dataframe(
        [
            {
                "실행 시각": run["created_at"].replace("T", " "),
                "코드 생성": run["generator"],
                # 버전을 저장하기 전의 LLM 결과는 모두 첫 프롬프트로 만든 것이다.
                "프롬프트": "-" if run["generator"] == "mock" else f"v{run.get('prompt_version', 1)}",
                "TC 묶음": testset_label(run),
                "TC 수": len(run["results"]),
                **{label: format_ratio(run["metrics"][key]) for key, label in METRIC_LABELS.items()},
                "걸린 시간(초)": run["elapsed_sec"],
            }
            for run in runs.values()
        ],
        hide_index=True,
    )
    st.caption("TC 묶음과 수가 같은 실행끼리 비교하세요. mock은 LLM 성능이 아닙니다.")


def main() -> None:
    st.set_page_config(page_title="웹 테스트 에이전트", layout="wide")
    st.title("웹 테스트 에이전트")

    with st.sidebar:
        st.header("실행 설정")
        default = PROVIDERS.index(DEFAULT_PROVIDER) if DEFAULT_PROVIDER in PROVIDERS else 0
        provider = st.radio("모드", PROVIDERS, default, format_func=PROVIDER_LABELS.get)
        model, url = choose_model() if provider == "ollama" else ("", "")
        testset = st.radio("TC 묶음", TESTSETS, format_func=TESTSET_LABELS.get)
        testcases = {tc["id"]: tc for tc in load_testcases(testset)}
        selected = st.multiselect(
            "실행할 TC",
            list(testcases),
            placeholder="전체",
            format_func=lambda key: f"{key} {testcases[key]['title']}",
        )
        ready = provider == "mock" or bool(model)
        clicked = st.button("테스트 실행", type="primary", disabled=not ready, width="stretch")
        st.caption("실행 중에 설정을 바꾸면 실행이 중단됩니다.")

    if clicked:
        chosen = [testcases[key] for key in selected or testcases]
        run_selected(chosen, testset, provider, model, url)

    runs = load_runs(OUTPUT_DIR)
    if not runs:
        st.write("아직 실행한 결과가 없습니다. 왼쪽에서 모드를 고르고 **테스트 실행**을 누르세요.")
        return

    result_tab, comparison_tab = st.tabs(["실행 결과", "지난 실행 비교"])
    with result_tab:
        name = st.selectbox(
            "볼 실행", runs, format_func=lambda key: run_label(runs[key]), key="selected_run"
        )
        show_run(name, runs[name])
    with comparison_tab:
        show_comparison(runs)


main()
