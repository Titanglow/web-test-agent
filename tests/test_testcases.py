"""TC와 정답표가 실제 앱 동작과 맞는지 브라우저로 확인한다."""

import pytest

from agent.pipeline import TESTCASE_DIR, TESTSETS, load_answer_key, load_testcases
from library_app import ALL_BUGS, Bug
from library_app.server import running_app

from reference_scripts import REFERENCE

TESTCASES = {testset: load_testcases(testset) for testset in TESTSETS}
ANSWER_KEYS = {testset: load_answer_key(testset) for testset in TESTSETS}
BUG_TESTCASES = {
    (Bug(bug), tc_id) for key in ANSWER_KEYS.values() for bug, tc_id in key.items()
}

APP_VERSIONS = {
    "normal": frozenset(),
    **{bug.value: frozenset({bug}) for bug in Bug},
    "all-bugs": ALL_BUGS,
}


def test_testcase_format():
    testcases = [tc for testset in TESTSETS for tc in TESTCASES[testset]]
    assert [tc["id"] for tc in testcases] == list(REFERENCE)
    for tc in testcases:
        assert set(tc) == {"id", "title", "precondition", "steps", "expected"}
        assert tc["steps"] and tc["expected"]


def test_library_answer_key_covers_every_bug():
    assert set(ANSWER_KEYS["library"]) == ALL_BUGS


@pytest.mark.parametrize("testset", TESTSETS)
def test_answer_key_uses_its_own_testcases_once(testset):
    caught_by = list(ANSWER_KEYS[testset].values())
    assert len(set(caught_by)) == len(caught_by)
    assert set(caught_by) <= {tc["id"] for tc in TESTCASES[testset]}


@pytest.mark.parametrize("testset", TESTSETS)
def test_testcases_do_not_leak_bugs(testset):
    text = (TESTCASE_DIR / f"{testset}.yaml").read_text(encoding="utf-8")
    assert "BUG-" not in text


@pytest.mark.parametrize("tc_id", REFERENCE)
@pytest.mark.parametrize("version", APP_VERSIONS)
def test_only_the_matching_testcase_fails(page, version, tc_id):
    bugs = APP_VERSIONS[version]
    should_fail = any((bug, tc_id) in BUG_TESTCASES for bug in bugs)

    with running_app(bugs) as base_url:
        if should_fail:
            # 셀렉터 오류나 시간 초과가 아니라 기대결과 불일치로 실패해야 한다.
            with pytest.raises(AssertionError):
                REFERENCE[tc_id](page, base_url)
        else:
            REFERENCE[tc_id](page, base_url)
