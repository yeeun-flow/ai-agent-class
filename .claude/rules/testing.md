# Testing Rules

- 새 기능에는 반드시 테스트를 함께 작성한다.
- DB·외부 API는 실제 연결로 테스트한다 (mock 금지).
- 테스트 파일명: `test_*.py` 또는 `*.test.ts`.
- CI가 없는 환경에서도 `pytest` / `npm test` 로 로컬 실행 확인 후 커밋한다.
