[화면 안내]
로그인 화면 (/login)
- 입력칸 라벨: "아이디", "비밀번호". 버튼: "로그인"
- 로그인에 성공하면 도서 검색 화면(/books)으로 이동한다.

공통
- 로그인하면 위쪽에 사용자 이름(data-testid="user-name")과 링크 "도서 검색", "내 대출", 버튼 "로그아웃"이 있다.
- 처리 결과 메시지는 data-testid="message"에 나온다. 오류 메시지는 role="alert", 성공 메시지는 role="status"다.

도서 검색 화면 (/books)
- 입력칸 라벨: "검색어 (제목 또는 저자)". 버튼: "검색"
- 도서 한 권이 한 줄(data-testid="book-row")이다. 줄 안에 제목, 저자, 상태(data-testid="book-status"), 버튼 "대출"이 있다.
- 결과가 없으면 data-testid="no-result"에 문구가 나온다.
- 대출 버튼을 누르면 메시지와 함께 전체 도서 목록이 다시 나온다.

내 대출 화면 (/loans)
- 대출한 도서 한 권이 한 줄(data-testid="loan-row")이다. 줄 안에 제목, 저자, 버튼 "반납"이 있다.
