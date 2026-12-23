"""일부러 심는 버그 목록.

앱은 켜진 버그만 다르게 동작한다. 화면에는 버그 버전이라는 표시를 하지 않는다.
표시가 있으면 LLM이 정답을 미리 알게 되기 때문이다.
"""

from enum import Enum


class Bug(str, Enum):
    WRONG_PASSWORD_ACCEPTED = "BUG-01"
    AUTHOR_SEARCH_BROKEN = "BUG-02"
    CASE_SENSITIVE_SEARCH = "BUG-03"
    LOAN_LIMIT_IGNORED = "BUG-04"
    STATUS_NOT_UPDATED = "BUG-05"


ALL_BUGS = frozenset(Bug)
