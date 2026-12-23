"""생성된 코드를 실행하는 자식 프로세스. python -m agent.runner CODE BASE_URL RESULT

브라우저는 base_url 밖의 주소에 접속하지 못한다.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import Page, expect, sync_playwright

from .models import Outcome

ACTION_TIMEOUT_MS = 5000
EXPECT_TIMEOUT_MS = 3000


def run_code(code: str, page: Page, base_url: str) -> tuple[Outcome, str]:
    namespace: dict = {}
    try:
        exec(compile(code, "generated_test.py", "exec"), namespace)
        namespace["run"](page, base_url)
    except AssertionError as error:
        message = str(error) or "assert 조건이 거짓입니다."
        # 셀렉터가 여러 요소를 가리키는 것은 앱이 아니라 테스트 코드의 문제다.
        if "strict mode violation" in message:
            return Outcome.EXECUTION_ERROR, message
        return Outcome.FAIL, message
    except Exception as error:
        return Outcome.EXECUTION_ERROR, f"{type(error).__name__}: {error}"
    return Outcome.PASS, ""


def execute(code: str, base_url: str) -> tuple[Outcome, str]:
    allowed = urlsplit(base_url)
    blocked: list[str] = []

    def guard(route) -> None:
        url = urlsplit(route.request.url)
        if (url.scheme, url.netloc) == (allowed.scheme, allowed.netloc):
            route.continue_()
        else:
            # 외부 요청은 모두 막는다. 다만 광고 차단 프로그램 등이 페이지에 끼워 넣은 스크립트
            # 요청은 테스트 코드의 잘못이 아니므로, 페이지 이동만 실행 오류로 본다.
            if route.request.is_navigation_request():
                blocked.append(route.request.url)
            route.abort()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ.get("CHROMIUM_PATH") or None,
            # 리다이렉트처럼 route를 거치지 않는 요청도 외부로 나가지 못하게 한다.
            args=[f"--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE {allowed.hostname}"],
        )
        context = browser.new_context(service_workers="block")
        context.set_default_timeout(ACTION_TIMEOUT_MS)
        context.route("**/*", guard)
        expect.set_options(timeout=EXPECT_TIMEOUT_MS)
        outcome, detail = run_code(code, context.new_page(), base_url)
        browser.close()

    if blocked:
        return Outcome.EXECUTION_ERROR, f"허용하지 않은 주소 접속을 막았습니다: {blocked[0]}"
    return outcome, detail


def main() -> None:
    code_path, base_url, result_path = sys.argv[1:]
    outcome, detail = execute(Path(code_path).read_text(encoding="utf-8"), base_url)
    result = {"outcome": outcome.value, "detail": detail}
    Path(result_path).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
