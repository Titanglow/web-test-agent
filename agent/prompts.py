from __future__ import annotations

from .models import RunResult, TestCase

SYSTEM = "너는 웹 QA 엔지니어다. 자연어 테스트케이스를 Python Playwright 코드로 정확히 옮긴다."

RULES = """\
규칙:
- 파이썬 코드 블록 하나만 답한다.
- 함수는 run(page, base_url) 하나만 만든다. 브라우저와 page는 이미 준비되어 있다.
- import는 `from playwright.sync_api import expect`와 `import re`만 쓴다.
- 주소는 page.goto(f"{base_url}/login")처럼 base_url로 시작한다. 다른 주소를 적지 않는다.
- 사전조건도 코드로 직접 수행한다. 로그인이 필요하면 로그인부터 한다.
- 기대결과를 expect(...).to_...() 또는 assert로 확인한다. 기대결과에 큰따옴표로 적힌 문구는 모두 확인한다.
- try, if, while, return, with, lambda, 다른 함수나 클래스는 쓰지 않는다.
- 기대결과와 다르면 테스트가 실패해야 한다. 앱이 틀렸을 가능성에 맞춰 기대값을 바꾸지 않는다.

예시(형식 참고용):
```python
from playwright.sync_api import expect


def run(page, base_url):
    page.goto(f"{base_url}/login")
    page.get_by_label("아이디").fill("someone")
    page.get_by_role("button", name="로그인").click()
    expect(page.get_by_role("alert")).to_have_text("표시될 문구")
```"""


def format_testcase(tc: TestCase) -> str:
    steps = "\n".join(f"{number}. {step}" for number, step in enumerate(tc.steps, 1))
    return (
        f"[테스트케이스 {tc.id}] {tc.title}\n"
        f"사전조건: {tc.precondition}\n"
        f"절차:\n{steps}\n"
        f"기대결과: {tc.expected}"
    )


def generation_prompt(
    tc: TestCase, page_guide: str, previous_code: str = "", problems: list[str] | None = None
) -> str:
    parts = [RULES, page_guide.strip(), format_testcase(tc)]
    if problems:
        listed = "\n".join(f"- {problem}" for problem in problems)
        parts.append(
            f"앞서 만든 코드가 검사를 통과하지 못했다.\n```python\n{previous_code}\n```\n"
            f"문제:\n{listed}\n문제를 모두 고친 전체 코드를 다시 작성한다."
        )
    return "\n\n".join(parts)


def explanation_prompt(tc: TestCase, code: str, result: RunResult) -> str:
    return (
        f"{format_testcase(tc)}\n\n실행한 코드:\n```python\n{code}\n```\n\n"
        f"실행 결과: {result.outcome.value}\n오류 내용:\n{result.detail}\n\n"
        "왜 이런 결과가 나왔는지 한국어 두 문장 이내로 설명한다. "
        "앱의 문제인지 테스트 코드의 문제인지 오류 내용을 근거로 말하고, 근거가 부족하면 모른다고 한다. "
        "결과 자체는 바꾸지 않는다."
    )
