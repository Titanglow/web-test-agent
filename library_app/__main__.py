"""python -m library_app [--buggy] [--port 5000]"""

import argparse

from .app import create_app
from .bugs import ALL_BUGS
from .server import HOST


def main() -> None:
    parser = argparse.ArgumentParser(description="가짜 도서관 웹앱 실행")
    parser.add_argument("--buggy", action="store_true", help="버그 5개를 심은 버전으로 실행")
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()
    create_app(ALL_BUGS if args.buggy else ()).run(host=HOST, port=args.port)


if __name__ == "__main__":
    main()
