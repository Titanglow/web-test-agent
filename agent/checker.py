"""생성된 코드를 실행하기 전에 AST로 검사한다.

확인하는 것은 네 가지다.
1. TC의 기대결과를 실제로 확인하는 assert가 있는가.
2. 사전조건에 적힌 일을 코드에서 직접 하는가.
3. 허용한 문법, 이름, 메서드만 쓰고 가짜 웹앱 주소에만 접속하는가.
4. 실행하면 반드시 오류가 나는 Playwright 사용법이 없는가.
"""

from __future__ import annotations

import ast
import re

from playwright.sync_api import LocatorAssertions, PageAssertions

from .models import TestCase

ALLOWED_IMPORTS = {"re": None, "playwright.sync_api": {"Page", "expect"}}
ALLOWED_BUILTINS = set(
    "all any bool enumerate int len list print range set sorted str sum tuple zip".split()
)
ALLOWED_ATTRIBUTES = set(
    # page와 locator
    "goto get_by_alt_text get_by_label get_by_placeholder get_by_role get_by_test_id get_by_text "
    "get_by_title locator filter nth first last and_ or_ click dblclick fill clear press "
    "press_sequentially check uncheck select_option focus hover count all inner_text text_content "
    "all_inner_texts all_text_contents input_value get_attribute is_visible is_hidden is_enabled "
    "is_disabled is_checked url title wait_for wait_for_url wait_for_load_state reload go_back "
    # 문자열과 목록
    "strip lower upper casefold split replace startswith endswith join append "
    # re
    "compile escape search match fullmatch IGNORECASE".split()
)
ASSERTION_METHODS = {
    name
    for assertions in (LocatorAssertions, PageAssertions)
    for name in dir(assertions)
    if name.startswith(("to_", "not_to_"))
}
# page에서 바로 부르면 첫 인자로 요소가 아니라 셀렉터 문자열을 받는 메서드
SELECTOR_METHODS = set(
    "click dblclick fill press check uncheck select_option focus hover inner_text text_content "
    "input_value get_attribute is_visible is_hidden is_enabled is_disabled is_checked".split()
)
FORBIDDEN_NODES = {
    ast.Try: "try",
    ast.TryStar: "try",
    ast.If: "if",
    ast.While: "while",
    ast.With: "with",
    ast.Return: "return",
    ast.Lambda: "lambda",
    ast.ClassDef: "class",
    ast.AsyncFunctionDef: "async def",
    ast.Global: "global",
    ast.Nonlocal: "nonlocal",
    ast.Match: "match",
    ast.Delete: "del",
    ast.Break: "break",
    ast.Continue: "continue",
    ast.NamedExpr: ":=",
}
# 사전조건에 이 표현이 있으면 같은 이름의 버튼을 누르는 코드가 있어야 한다.
# "대출한 도서가 하나도 없는 상태"는 대출하지 않았다는 뜻이라 뺀다.
PRECONDITION_ACTIONS = {
    name: re.compile(rf"{name}(했|해|한 (?!\S+ (?:(?:하나도|한 권도|아직|전혀) )?없))")
    for name in ("로그인", "로그아웃", "대출", "반납")
}
# TC에서 따옴표로 묶은 값, 시각, 숫자
VALUE_PATTERN = re.compile(r"""'[^'\n]+'|"[^"\n]+"|(?<![\w:])\d+(?::\d+)?""")
URL_PATTERN = re.compile(r"://|^\s*//|^\s*(javascript|file|data|about|view-source):", re.IGNORECASE)


def check_code(code: str, tc: TestCase) -> list[str]:
    """문제 목록을 돌려준다. 비어 있으면 통과다."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError) as error:
        return [f"파이썬 문법 오류: {error}"]

    run = _find_run(tree)
    if run is None:
        return ["모듈에는 import와 run(page, base_url) 함수 하나만 있어야 한다."]

    problems = [
        *_check_safety(tree, run),
        *_check_usage(run),
        *_check_precondition(run, tc),
        *_check_assertions(run, tc),
    ]
    return list(dict.fromkeys(problems))


def dropped_values(old_code: str, new_code: str, tc: TestCase) -> list[str]:
    """TC에 적힌 값 중 이전 코드에는 있었는데 새 코드에서 사라진 것.

    실행 오류를 고치면서 되는 값으로 바꿔 넣으면 TC와 다른 테스트가 된다.
    """
    text = "\n".join([tc.precondition, *tc.steps, tc.expected])
    old, new = _constants(old_code), _constants(new_code)
    return [
        value
        for value in dict.fromkeys(match.group().strip("'\"") for match in VALUE_PATTERN.finditer(text))
        if _contains(old, value) and not _contains(new, value)
    ]


def _constants(code: str) -> list[str]:
    return [str(node.value) for node in ast.walk(ast.parse(code)) if isinstance(node, ast.Constant)]


def _contains(constants: list[str], value: str) -> bool:
    # 숫자 1이 "10:00" 안에서 발견되지 않게 앞뒤가 숫자인 경우는 뺀다.
    pattern = re.compile(rf"(?<![\d:]){re.escape(value)}(?![\d:])")
    return any(pattern.search(constant) for constant in constants)


def _find_run(tree: ast.Module) -> ast.FunctionDef | None:
    others = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    if len(others) != 1 or not isinstance(others[0], ast.FunctionDef):
        return None
    run = others[0]
    args = run.args
    extras = args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults
    names = [arg.arg for arg in args.args]
    if run.name != "run" or names != ["page", "base_url"] or extras or run.decorator_list:
        return None
    return run


def _check_safety(tree: ast.Module, run: ast.FunctionDef) -> list[str]:
    problems = []
    imported = set()
    assigned = {
        node.id
        for node in ast.walk(run)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name != "re" or alias.asname:
                    problems.append(f"허용하지 않는 import: {alias.name}")
                imported.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            allowed = ALLOWED_IMPORTS.get(node.module or "") or set()
            for alias in node.names:
                if alias.name not in allowed or alias.asname:
                    problems.append(f"허용하지 않는 import: {node.module}.{alias.name}")
                imported.add(alias.asname or alias.name)

    reserved = {"page", "base_url", "expect", "re"} & assigned
    if reserved:
        problems.append(f"다시 정의할 수 없는 이름: {', '.join(sorted(reserved))}")

    known = imported | assigned | ALLOWED_BUILTINS | {"page", "base_url"}
    for node in ast.walk(run):
        for forbidden, label in FORBIDDEN_NODES.items():
            if isinstance(node, forbidden):
                problems.append(f"쓸 수 없는 문법: {label}")
        if isinstance(node, ast.FunctionDef) and node is not run:
            problems.append("run 안에 다른 함수를 만들 수 없다.")
        elif isinstance(node, ast.Name) and node.id not in known and node.id != "None":
            problems.append(f"허용하지 않거나 정의되지 않은 이름: {node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith(("to_", "not_to_")) and node.attr not in ASSERTION_METHODS:
                problems.append(
                    f"Playwright에 없는 확인 메서드: {node.attr}. to_be_visible, to_have_text, "
                    "to_contain_text, to_have_count, to_have_url 중에서 쓴다."
                )
            elif node.attr not in ALLOWED_ATTRIBUTES | ASSERTION_METHODS:
                problems.append(
                    f"허용하지 않는 속성 또는 메서드: {node.attr}. "
                    "요소는 get_by_role, get_by_test_id, filter로 찾는다."
                )
            if node.attr == "goto" and not _is_called_with_base_url(run, node):
                problems.append("page.goto()의 주소는 base_url로 시작해야 한다.")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if URL_PATTERN.search(node.value):
                problems.append(f"직접 적은 주소는 쓸 수 없다: {node.value[:60]}")
    return problems


def _check_usage(run: ast.FunctionDef) -> list[str]:
    """Playwright의 오류 문구만으로는 고치기 어려운 실수를 고친 코드와 함께 알려 준다."""
    sources = _variable_sources(run)
    problems = []
    for node in ast.walk(run):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        method, owner = node.func.attr, node.func.value

        if method in SELECTOR_METHODS and isinstance(owner, ast.Name) and owner.id == "page":
            if not node.args and not any(k.arg == "selector" for k in node.keywords):
                problems.append(
                    f"어느 요소인지 빠졌다: {ast.unparse(node)}. page가 아니라 요소를 먼저 찾아서 "
                    f'부른다. 예: page.get_by_label("라벨 이름").{method}(...)'
                )
            elif node.args and "page" in _trace(node.args[0], sources)[0]:
                target, *rest = node.args
                fixed = ast.Call(ast.Attribute(target, method, ast.Load()), rest, node.keywords)
                problems.append(_replace_message(node, fixed))
        elif method in ASSERTION_METHODS:
            fixed = _move_into_expect(node)
            if fixed:
                problems.append(_replace_message(node, fixed))
    return problems


def _replace_message(wrong: ast.Call, fixed: ast.Call) -> str:
    return f"{ast.unparse(wrong)} 는 실행할 수 없다. {ast.unparse(fixed)} 로 바꾼다."


def _move_into_expect(assertion: ast.Call) -> ast.Call | None:
    """expect(A).get_by_test_id("b").to_have_text("c")를 expect(A.get_by_test_id("b"))로 옮긴다."""
    chain = []
    node = assertion.func.value
    while isinstance(node, (ast.Call, ast.Attribute)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            break
        chain.append(node)
        node = node.func if isinstance(node, ast.Call) else node.value
    is_expect = isinstance(node, ast.Call) and node.func.id == "expect" and node.args
    if not chain or not is_expect:
        return None

    inner = node.args[0]
    for link in reversed(chain):
        if isinstance(link, ast.Attribute):
            inner = ast.Attribute(inner, link.attr, ast.Load())
        else:
            inner = ast.Call(inner, link.args, link.keywords)
    expect_call = ast.Call(node.func, [inner, *node.args[1:]], node.keywords)
    function = ast.Attribute(expect_call, assertion.func.attr, ast.Load())
    return ast.Call(function, assertion.args, assertion.keywords)


def _is_called_with_base_url(run: ast.FunctionDef, attribute: ast.Attribute) -> bool:
    for node in ast.walk(run):
        if isinstance(node, ast.Call) and node.func is attribute:
            url = node.args[0] if node.args else None
            while isinstance(url, ast.BinOp) and isinstance(url.op, ast.Add):
                url = url.left
            if isinstance(url, ast.JoinedStr) and url.values:
                first = url.values[0]
                url = first.value if isinstance(first, ast.FormattedValue) else None
            return isinstance(url, ast.Name) and url.id == "base_url"
    return False


def _check_precondition(run: ast.FunctionDef, tc: TestCase) -> list[str]:
    sources = _variable_sources(run)
    clicked: set[str] = set()
    for node in ast.walk(run):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "click"
        ):
            clicked |= _trace(node.func.value, sources)[1]

    return [
        f"사전조건에 적힌 {name}을 하는 코드가 없다. 앱은 빈 상태로 시작하므로 "
        f'"{name}" 버튼을 누르는 코드를 절차보다 먼저 넣는다.'
        for name, pattern in PRECONDITION_ACTIONS.items()
        if pattern.search(tc.precondition) and name not in clicked
    ]


def _check_assertions(run: ast.FunctionDef, tc: TestCase) -> list[str]:
    sources = _variable_sources(run)
    checked_texts: set[str] = set()
    found = False

    for expression in _assertions(run.body, sources):
        if any(isinstance(node, ast.Or) for node in ast.walk(expression)):
            continue  # "A or True"처럼 항상 참이 될 수 있다.
        names, texts = _trace(expression, sources)
        if "page" not in names:
            continue  # 화면을 보지 않는 assert는 확인이 아니다.
        found = True
        checked_texts |= texts

    if not found:
        return ["화면 내용을 확인하는 assert 또는 expect가 없다."]

    # 기대결과에 큰따옴표로 적힌 문구가 assert 어딘가에 쓰였는지 본다.
    expected_texts = re.findall(r'"([^"]+)"', tc.expected)
    return [
        f'기대결과의 "{expected}" 문구를 확인하는 assert가 없다. 문구를 to_have_text에 쓰거나 '
        f'filter(has_text="{expected}")로 찾은 요소를 expect로 확인한다.'
        for expected in expected_texts
        if not any(expected in text for text in checked_texts)
    ]


def _variable_sources(run: ast.FunctionDef) -> dict[str, list[ast.expr]]:
    """변수 이름 -> 그 변수에 값을 준 식."""
    sources: dict[str, list[ast.expr]] = {}
    for node in ast.walk(run):
        if isinstance(node, ast.Assign):
            pairs = [(target, node.value) for target in node.targets]
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)) and node.value:
            pairs = [(node.target, node.value)]
        elif isinstance(node, (ast.For, ast.comprehension)):
            pairs = [(node.target, node.iter)]
        else:
            continue
        for target, value in pairs:
            for name in ast.walk(target):
                if isinstance(name, ast.Name):
                    sources.setdefault(name.id, []).append(value)
    return sources


def _trace(expression: ast.expr, sources: dict[str, list[ast.expr]]) -> tuple[set[str], set[str]]:
    """식이 변수를 거쳐 닿는 이름과 문자열을 모은다."""
    names: set[str] = set()
    texts: set[str] = set()
    pending = [expression]
    while pending:
        for node in ast.walk(pending.pop()):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                texts.add(node.value)
            elif isinstance(node, ast.Name) and node.id not in names:
                names.add(node.id)
                pending.extend(sources.get(node.id, []))
    return names, texts


def _assertions(body: list[ast.stmt], sources: dict[str, list[ast.expr]]) -> list[ast.expr]:
    """반드시 실행되는 assert와 expect 식만 모은다."""
    found = []
    for statement in body:
        if isinstance(statement, ast.Assert):
            found.append(statement.test)
        elif isinstance(statement, ast.Expr) and _is_expect_call(statement.value):
            found.append(statement.value)
        elif isinstance(statement, ast.For):
            names, _ = _trace(statement.iter, sources)
            # 화면에서 읽은 목록은 비어 있을 수 있어 그 안의 assert는 실행을 보장하지 못한다.
            if "page" not in names:
                found.extend(_assertions(statement.body, sources))
    return found


def _is_expect_call(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in ASSERTION_METHODS
        and isinstance(node.func.value, ast.Call)
        and isinstance(node.func.value.func, ast.Name)
        and node.func.value.func.id == "expect"
    )
