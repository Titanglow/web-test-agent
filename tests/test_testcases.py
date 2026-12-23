"""TC 10개와 정답표가 실제 앱 동작과 맞는지 브라우저로 확인한다."""

from pathlib import Path

import pytest
import yaml

from library_app import ALL_BUGS, Bug
from library_app.server import running_app

from reference_scripts import REFERENCE

TESTCASE_DIR = Path(__file__).parent.parent / "testcases"
TESTCASES = yaml.safe_load((TESTCASE_DIR / "library.yaml").read_text(encoding="utf-8"))
ANSWER_KEY = yaml.safe_load((TESTCASE_DIR / "answer_key.yaml").read_text(encoding="utf-8"))
CAUGHT_BY = {Bug(row["bug"]): row["caught_by"] for row in ANSWER_KEY}

APP_VERSIONS = {
    "normal": frozenset(),
    **{bug.value: frozenset({bug}) for bug in Bug},
    "all-bugs": ALL_BUGS,
}


def test_testcase_format():
    assert [tc["id"] for tc in TESTCASES] == list(REFERENCE)
    for tc in TESTCASES:
        assert set(tc) == {"id", "title", "precondition", "steps", "expected"}
        assert tc["steps"] and tc["expected"]


def test_answer_key_covers_every_bug_once():
    assert set(CAUGHT_BY) == ALL_BUGS
    assert len(set(CAUGHT_BY.values())) == len(ALL_BUGS)


def test_testcases_do_not_leak_bugs():
    text = (TESTCASE_DIR / "library.yaml").read_text(encoding="utf-8")
    assert "BUG-" not in text


@pytest.mark.parametrize("tc_id", REFERENCE)
@pytest.mark.parametrize("version", APP_VERSIONS)
def test_only_the_matching_testcase_fails(page, version, tc_id):
    bugs = APP_VERSIONS[version]
    should_fail = tc_id in {CAUGHT_BY[bug] for bug in bugs}

    with running_app(bugs) as base_url:
        if should_fail:
            # 셀렉터 오류나 시간 초과가 아니라 기대결과 불일치로 실패해야 한다.
            with pytest.raises(AssertionError):
                REFERENCE[tc_id](page, base_url)
        else:
            REFERENCE[tc_id](page, base_url)
