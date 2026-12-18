# `dev-metrics` — Portable AI & Engineering Delivery Metrics Extractor

다른 회사나 새로운 프로젝트로 이동해도 **특정 AI 도구(Copilot·Cursor·Claude 등)나 유료 SaaS에 종속되지 않고** 바로 꽂아 쓸 수 있는 경량 지표 추출 CLI입니다.

- **외부 의존성 0개:** Python 3.11+ 표준 라이브러리(`tomllib`, `subprocess`, `json`)만 사용합니다.
- **보안 안전:** 소스코드 원문을 저장하지 않고, 커밋·PR·변경 라인 범위(Hunk) 메타데이터만 추출합니다. 기여자 정보는 기본적으로 SHA-256 익명화됩니다.
- **속도 + 품질 가드레일 동시 측정:** DORA · DX AI Measurement Framework · GitClear(Code Churn) · Faros AI(리뷰 병목) 기준을 반영했습니다.

---

## 측정하는 핵심 지표

| 축 | 지표 | 출처 |
|---|---|---|
| **처리량 (Throughput)** | 주간 커밋 수, 주간 머지 PR 수 | Git / `gh` CLI |
| **사이클 타임 (Cycle Time)** | Coding Time(첫 커밋→PR 오픈), Review Wait(오픈→첫 리뷰), Total Cycle Time (P50 / P90) | `gh` CLI |
| **배치 크기 (Batch Size)** | 커밋·PR 변경 라인 수 (P50 / P90, lockfile/생성 파일 제외) | Git / `gh` CLI |
| **코드 품질 (Quality)** | **14일 Code Churn**(추가 후 14일 내 동일 라인 재수정·삭제 비율), 리뷰 라운드 수 | Git Hunk / `gh` CLI |
| **안정성 (Stability)** | Hotfix / Revert 커밋·PR 비율 (변경 실패율 근사치) | Git / `gh` CLI |
| **비교 분석** | **Before / After 기간 비교** 및 **AI-Assisted vs General 코호트 비교** | Config / CLI |

---

## 빠른 시작

### 1) 설치 없이 바로 실행 (권장)
```bash
PYTHONPATH=tools/dev-metrics/src python3 -m dev_metrics run --repo /path/to/target-repo
```

### 2) Editable 설치 후 `dev-metrics` 명령으로 실행
```bash
pip install -e tools/dev-metrics
dev-metrics init -o /path/to/target-repo/metrics.config.toml
dev-metrics run -c /path/to/target-repo/metrics.config.toml --out-md report.md
```

### 3) Before / After 기간 비교 + GitHub PR 지표 포함
```bash
PYTHONPATH=tools/dev-metrics/src python3 -m dev_metrics run \
  --repo /path/to/target-repo \
  --vcs github \
  --baseline 2026-01-01:2026-03-31 \
  --current 2026-04-01:2026-06-30 \
  --out-md report.md \
  --out-json report.json
```

> `gh` CLI가 설치/로그인되지 않은 환경에서도 자동으로 `git-only` 모드로 폴백해 리포트를 생성합니다.

---

## 새 회사·프로젝트 적용 체크리스트

1. 대상 레포에 `metrics.config.toml` 생성 (`dev-metrics init`) 후 `main_branch`·`exclude_paths`만 수정
2. (선택) `templates/PULL_REQUEST_TEMPLATE.md`의 AI 체크박스 1줄을 `.github/PULL_REQUEST_TEMPLATE.md`에 추가하면 도구 종류와 무관하게 AI 코호트 비교 가능
3. (선택) `templates/weekly-metrics.yml`을 `.github/workflows/`에 복사하면 매주 GitHub Actions Summary로 자동 발행
