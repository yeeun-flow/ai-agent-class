"""Markdown report generator for dev-metrics."""

from __future__ import annotations

from dev_metrics.analyzer import AnalysisResult, PeriodSummary


def _fmt(val: float | int | None, suffix: str = "") -> str:
    if val is None:
        return "N/A"
    if isinstance(val, int):
        return f"{val:,}{suffix}"
    return f"{val:,.2f}{suffix}"


def _delta(before: float | int | None, after: float | int | None) -> str:
    if before is None or after is None:
        return "-"
    if before == 0:
        return "N/A" if after != 0 else "0%"
    pct = ((after - before) / abs(before)) * 100.0
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.1f}%"


def _render_comparison_table(left: PeriodSummary, right: PeriodSummary) -> list[str]:
    rows = [
        ("기간", f"{left.start_date or '-'} ~ {left.end_date or '-'}", f"{right.start_date or '-'} ~ {right.end_date or '-'}", "-"),
        ("주간 커밋 처리량", _fmt(left.commits_per_week, "/주"), _fmt(right.commits_per_week, "/주"), _delta(left.commits_per_week, right.commits_per_week)),
        ("커밋 크기 (P50 / P90)", f"{_fmt(left.commit_size_p50)} / {_fmt(left.commit_size_p90)}", f"{_fmt(right.commit_size_p50)} / {_fmt(right.commit_size_p90)}", _delta(left.commit_size_p50, right.commit_size_p50)),
        ("Code Churn (단기 재수정률)", _fmt(left.code_churn_rate_pct, "%"), _fmt(right.code_churn_rate_pct, "%"), _delta(left.code_churn_rate_pct, right.code_churn_rate_pct)),
        ("Hotfix/Revert 비율 (커밋)", _fmt(left.hotfix_commit_rate_pct, "%"), _fmt(right.hotfix_commit_rate_pct, "%"), _delta(left.hotfix_commit_rate_pct, right.hotfix_commit_rate_pct)),
    ]

    if left.pr_count > 0 or right.pr_count > 0:
        rows.extend(
            [
                ("주간 PR 처리량", _fmt(left.prs_per_week, "/주"), _fmt(right.prs_per_week, "/주"), _delta(left.prs_per_week, right.prs_per_week)),
                ("PR Coding Time (P50)", _fmt(left.coding_hours_p50, "h"), _fmt(right.coding_hours_p50, "h"), _delta(left.coding_hours_p50, right.coding_hours_p50)),
                ("PR Review Wait (P50)", _fmt(left.review_wait_hours_p50, "h"), _fmt(right.review_wait_hours_p50, "h"), _delta(left.review_wait_hours_p50, right.review_wait_hours_p50)),
                ("PR Total Cycle Time (P50)", _fmt(left.total_pr_cycle_hours_p50, "h"), _fmt(right.total_pr_cycle_hours_p50, "h"), _delta(left.total_pr_cycle_hours_p50, right.total_pr_cycle_hours_p50)),
                ("PR 크기 (P50 / P90)", f"{_fmt(left.pr_size_p50)} / {_fmt(left.pr_size_p90)}", f"{_fmt(right.pr_size_p50)} / {_fmt(right.pr_size_p90)}", _delta(left.pr_size_p50, right.pr_size_p50)),
                ("PR 리뷰 라운드 (P50)", _fmt(left.review_rounds_p50), _fmt(right.review_rounds_p50), _delta(left.review_rounds_p50, right.review_rounds_p50)),
                ("PR Hotfix/Revert 비율", _fmt(left.pr_hotfix_rate_pct, "%"), _fmt(right.pr_hotfix_rate_pct, "%"), _delta(left.pr_hotfix_rate_pct, right.pr_hotfix_rate_pct)),
            ]
        )

    lines = [
        f"| 지표 | {left.label} | {right.label} | 변화율 |",
        "|---|---:|---:|---:|",
    ]
    for metric, lval, rval, dval in rows:
        lines.append(f"| {metric} | {lval} | {rval} | {dval} |")
    return lines


def render_markdown(result: AnalysisResult) -> str:
    o = result.overall
    lines: list[str] = [
        f"# Engineering & AI Productivity Report — `{result.project_name}`",
        "",
        f"- **수집 모드:** `{result.vcs_mode}`",
        f"- **분석 기간:** `{o.start_date or 'N/A'}` ~ `{o.end_date or 'N/A'}` ({o.weeks}주)",
        f"- **Code Churn 윈도우:** 머지/커밋 후 `{result.churn_window_days}일` 내 동일 라인 재수정·삭제",
        "",
    ]

    if result.warnings:
        lines.append("> **참고 / 경고**")
        for w in result.warnings:
            lines.append(f"> - {w}")
        lines.append("")

    lines.extend(
        [
            "## 1. 전체 요약 (Overall)",
            "",
            "| 축 | 지표 | 값 |",
            "|---|---|---:|",
            f"| **속도/처리량** | 커밋 수 / 주간 커밋 | {_fmt(o.commit_count)} ({_fmt(o.commits_per_week, '/주')}) |",
            f"| **배치 크기** | 커밋 크기 P50 / P90 (추가+삭제 줄) | {_fmt(o.commit_size_p50)} / {_fmt(o.commit_size_p90)} |",
            f"| **코드 품질** | {result.churn_window_days}일 Code Churn 비율 | {_fmt(o.code_churn_rate_pct, '%')} ({_fmt(o.churned_lines)} / {_fmt(o.total_added_lines)}줄) |",
            f"| **안정성** | Hotfix / Revert 커밋 비율 | {_fmt(o.hotfix_commit_rate_pct, '%')} |",
            f"| **AI 태깅** | AI 표기 커밋 비율 *(보조 지표)* | {_fmt(o.ai_tagged_commit_rate_pct, '%')} |",
            f"| **팀 규모** | 활성 기여자 수 (익명 집계) | {_fmt(o.active_contributors, '명')} |",
        ]
    )

    if o.pr_count > 0:
        lines.extend(
            [
                f"| **PR 처리량** | 머지 PR 수 / 주간 PR | {_fmt(o.pr_count)} ({_fmt(o.prs_per_week, '/주')}) |",
                f"| **PR 사이클** | Coding Time P50 / P90 | {_fmt(o.coding_hours_p50, 'h')} / {_fmt(o.coding_hours_p90, 'h')} |",
                f"| **PR 사이클** | Review Wait P50 / P90 | {_fmt(o.review_wait_hours_p50, 'h')} / {_fmt(o.review_wait_hours_p90, 'h')} |",
                f"| **PR 사이클** | Total Cycle Time P50 / P90 | {_fmt(o.total_pr_cycle_hours_p50, 'h')} / {_fmt(o.total_pr_cycle_hours_p90, 'h')} |",
                f"| **PR 크기** | 변경 라인 수 P50 / P90 | {_fmt(o.pr_size_p50)} / {_fmt(o.pr_size_p90)} |",
                f"| **PR 품질** | 리뷰 라운드 P50 / Hotfix 비율 | {_fmt(o.review_rounds_p50)} / {_fmt(o.pr_hotfix_rate_pct, '%')} |",
                f"| **AI 태깅** | AI 라벨·체크박스 PR 비율 | {_fmt(o.ai_tagged_pr_rate_pct, '%')} |",
            ]
        )

    lines.append("")
    section = 2

    if result.baseline and result.current:
        lines.append(f"## {section}. Before / After 기간 비교")
        lines.append("")
        lines.extend(_render_comparison_table(result.baseline, result.current))
        lines.append("")
        section += 1

    if result.ai_cohort and result.non_ai_cohort:
        lines.append(f"## {section}. AI-Assisted vs General 코호트 비교")
        lines.append("")
        lines.extend(_render_comparison_table(result.non_ai_cohort, result.ai_cohort))
        lines.append("")
        section += 1

    lines.append(f"## {section}. 품질 가드레일 진단")
    lines.append("")
    for diag in result.diagnostics:
        lines.append(f"- {diag}")
    lines.append("")

    return "\n".join(lines)
