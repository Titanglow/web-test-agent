import os

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture(scope="session")
def browser():
    # 설치된 크로미움을 직접 지정하고 싶을 때만 CHROMIUM_PATH를 쓴다.
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH") or None)
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    context = browser.new_context()
    context.set_default_timeout(5000)
    yield context.new_page()
    context.close()
