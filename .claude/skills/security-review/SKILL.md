# Security Review Skill

Triggered by: `/security-review`

## Procedure

1. `git diff main...HEAD` 로 변경 파일 목록 확인
2. OWASP Top 10 및 프롬프트 인젝션 취약점 점검 (AI 에이전트 코드 필수)
3. 하드코딩된 API 키/시크릿 여부 확인
4. 심각도별 결과 보고: Critical / High / Medium / Low
5. Critical·High 항목에 수정 방안 제시

## Reference

- checklist.md
