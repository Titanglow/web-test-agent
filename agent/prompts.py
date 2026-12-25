from __future__ import annotations

from .models import RunResult, TestCase

SYSTEM = "너는 웹 QA 엔지니어다. 자연어 테스트케이스를 Python Playwright 코드로 정확히 옮긴다."

# 프롬프트나 화면 안내를 바꾸면 올린다. 결과에 함께 저장해 바꾸기 전후를 구분한다.
PROMPT_VERSION = 5

MAX_ERROR_CHARS = 2000  # 오류 뒤에 붙는 화면 내용이 길어도 num_ctx를 넘지 않게 한다.

RULES = """\
규칙:
- 파이썬 코드 블록 하나만 답한다.
- 함수는 run(page, base_url) 하나만 만든다. 브라우저와 page는 이미 준비되어 있다.
- import는 `from playwright.sync_api import expect`와 `import re`만 쓴다.
- 주소는 page.goto(f"{base_url}/login")처럼 base_url로 시작한다. 다른 주소를 적지 않는다.
- 앱은 매번 아무도 로그인하지 않고 아무 데이터도 없는 상태로 시작한다. 사전조건에 "했다"고 적힌 일도 아직 일어나지 않았다.
- 그래서 사전조건에 적힌 일을 코드 앞부분에서 순서대로 모두 직접 한다. 다른 사용자가 한 일이면 그 사용자로 로그인해서 한다.
- expect는 기대결과에 적힌 내용에만 쓴다. 로그인이나 중간 단계가 잘됐는지는 확인하지 않는다. Playwright가 알아서 기다린다.
- 테스트케이스와 화면 안내에 없는 문구나 메시지를 지어내지 않는다.
- 기대결과에 큰따옴표로 적힌 문구는 모두 확인한다. 사라져야 하는 항목도 그 문구로 찾아서 없는지 확인한다.
- 기대결과의 항목이 어느 화면에 있는지 화면 안내에서 먼저 찾는다. 지금 화면에 없으면 그 화면으로 이동한 뒤 확인한다.
- 없어야 하는 항목은 to_have_count(0)으로만 확인한다. 같은 항목에 to_be_visible을 함께 쓰지 않는다.
- 메시지가 나온다고만 적혀 있고 정확한 문구가 없으면 문구를 비교하지 않고 메시지가 보이는지만 확인한다.
- 양식을 제출하기 전에 화면 안내에 적힌 그 양식의 입력칸과 선택 상자를 모두 채운다. 테스트케이스에 값이 없는 칸은 화면 안내와 요구사항에 맞는 정상 값으로 채워서, 확인하려는 것 말고 다른 이유로 거부되지 않게 한다. 테스트케이스가 비우라고 한 칸은 비워 둔다.
- 입력칸에 넣은 값은 화면 글자가 아니므로 to_have_text로 읽을 수 없다. 값은 to_have_value, 글자를 가리는 입력칸인지는 to_have_attribute("type", "password")로 확인한다.
- 확인 메서드는 to_be_visible, to_be_disabled, to_have_text, to_contain_text, to_have_count, to_have_url, to_have_value, to_have_attribute만 쓴다. 개수는 expect(목록).to_have_count(숫자)로 확인한다.
- 목록의 한 줄은 page.get_by_test_id("줄 id").filter(has_text="항목 이름")으로 찾고, 버튼이나 상태는 그 줄 안에서 찾는다.
- 같은 글자가 화면 여러 곳에 있을 수 있으니 get_by_text보다 get_by_role과 get_by_test_id를 먼저 쓴다.
- try, if, while, return, with, lambda, 다른 함수나 클래스는 쓰지 않는다.
- 기대결과와 다르면 테스트가 실패해야 한다. 앱이 틀렸을 가능성에 맞춰 기대값을 바꾸지 않는다.

예시(다른 앱. 사전조건: 장바구니에 "우산"과 "양말"을 담았다. 절차: "우산"을 뺀다. 기대결과: "우산"이 사라지고 "양말" 1개만 남는다):
```python
from playwright.sync_api import expect


def run(page, base_url):
    # 사전조건
    page.goto(f"{base_url}/products")
    page.get_by_test_id("product-row").filter(has_text="우산").get_by_role("button", name="담기").click()
    page.get_by_test_id("product-row").filter(has_text="양말").get_by_role("button", name="담기").click()

    # 절차
    page.goto(f"{base_url}/cart")
    umbrella = page.get_by_test_id("cart-row").filter(has_text="우산")
    umbrella.get_by_role("button", name="빼기").click()

    # 기대결과
    expect(umbrella).to_have_count(0)
    expect(page.get_by_test_id("cart-row")).to_have_count(1)
    expect(page.get_by_test_id("cart-row").filter(has_text="양말")).to_be_visible()
```"""


def format_testcase(tc: TestCase) -> str:
    steps = "\n".join(f"{number}. {step}" for number, step in enumerate(tc.steps, 1))
    return (
        f"[테스트케이스 {tc.id}] {tc.title}\n"
        f"사전조건(코드에서 먼저 직접 실행): {tc.precondition}\n"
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
            f"앞서 만든 코드에 문제가 있다.\n```python\n{previous_code}\n```\n"
            f"문제:\n{listed}\n문제를 모두 고친 전체 코드를 다시 작성한다."
        )
    return "\n\n".join(parts)


def execution_problems(error: str) -> list[str]:
    """실행 오류를 generation_prompt에 넣을 문제 목록으로 바꾼다."""
    return [
        "코드를 실행했더니 앱을 확인하기 전에 오류로 멈췄다. 오류 내용:\n"
        f"{error.strip()[:MAX_ERROR_CHARS]}",
        "오류를 낸 줄의 요소 찾는 방법, 메서드, 순서만 고친다. 테스트케이스에 적힌 입력값과 "
        "기대결과는 바꾸거나 빼지 않는다.",
    ]


def explanation_prompt(tc: TestCase, page_guide: str, code: str, result: RunResult) -> str:
    return (
        f"{page_guide.strip()}\n\n{format_testcase(tc)}\n\n실행한 코드:\n```python\n{code}\n```\n\n"
        f"실행 결과: {result.outcome.value}\n오류 내용:\n{result.detail}\n\n"
        "왜 이런 결과가 나왔는지 한국어 두 문장 이내로 설명한다. 다음 순서로 판단한다.\n"
        "1. 오류가 난 줄이 기대결과를 확인하는 줄인지, 사전조건이나 중간 단계의 줄인지 본다.\n"
        "2. 오류 내용의 Aria snapshot은 실패한 순간의 실제 화면이다. 기대결과와 비교한다.\n"
        "3. 화면 안내에 맞게 찾았는데 실제 화면이 기대결과와 다르면 앱의 문제일 가능성이 크다. "
        "화면 안내나 테스트케이스에 없는 것을 찾았으면 테스트 코드의 문제다.\n"
        "요소를 찾지 못했다는 것만으로 테스트 코드의 문제라고 하지 않는다. 근거가 부족하면 모른다고 한다."
    )
