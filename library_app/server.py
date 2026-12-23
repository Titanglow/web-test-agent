"""앱을 127.0.0.1에서만 띄우는 도우미."""

from __future__ import annotations

import threading
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from werkzeug.serving import WSGIRequestHandler, make_server

from .app import create_app
from .bugs import Bug

HOST = "127.0.0.1"


class QuietHandler(WSGIRequestHandler):
    """에이전트 출력에 요청 로그가 섞이지 않게 한다."""

    def log_request(self, *args) -> None:
        pass


@contextmanager
def running_app(bugs: Iterable[Bug] = (), port: int = 0) -> Iterator[str]:
    """새 상태의 앱을 띄우고 주소를 돌려준다. port=0이면 빈 포트를 쓴다."""
    server = make_server(
        HOST, port, create_app(bugs), threaded=True, request_handler=QuietHandler
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://{HOST}:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
