"""Metric aggregation, P50/P90 percentiles, cohort comparison, and guardrail diagnostics."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import date, datetime
import math

from dev_metrics.config import MetricsConfig, PeriodRange
from dev_metrics.gh_collector import PRRecord
from dev_metrics.git_collector import CommitRecord


@dataclass
class PeriodSummary:
    label: str
    start_date: str | None
    end_date: str | None
    weeks: float

    # Git-level metrics (always available)
    commit_count: int
    commits_per_week: float
    active_contributors: int
    total_added_lines: int
    total_deleted_lines: int
    churned_lines: int
    code_churn_rate_pct: float
    hotfix_commit_rate_pct: float
    ai_tagged_commit_rate_pct: float
    commit_size_p50: float
    commit_size_p90: float

    # PR-level metrics (populated when VCS=github and PRs exist)
    pr_count: int = 0
    prs_per_week: float = 0.0
    coding_hours_p50: float | None = None
    coding_hours_p90: float | None = None
    review_wait_hours_p50: float | None = None
    review_wait_hours_p90: float | None = None
    review_cycle_hours_p50: float | None = None
    total_pr_cycle_hours_p50: float | None = None
    total_pr_cycle_hours_p90: float | None = None
    pr_size_p50: float | None = None
    pr_size_p90: float | None = None
    review_rounds_p50: float | None = None
    pr_hotfix_rate_pct: float | None = None
    ai_tagged_pr_rate_pct: float | None = None


@dataclass
class AnalysisResult:
    project_name: str
    vcs_mode: str
    churn_window_days: int
    overall: PeriodSummary
    baseline: PeriodSummary | None = None
    current: PeriodSummary | None = None
    ai_cohort: PeriodSummary | None = None
    non_ai_cohort: PeriodSummary | None = None
    warnings: list[str] = None  # type: ignore[assignment]
    diagnostics: list[str] = None  # type: ignore[assignment]

    def to_dict(self) -> dict:
        return asdict(self)


def percentile(values: list[float], p: float) -> float | None:
    """Linear-interpolated percentile (0..100)."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(float(ordered[0]), 2)
    rank = (p / 100.0) * (len(ordered) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return round(float(ordered[low]), 2)
    interp = ordered[low] + (ordered[high] - ordered[low]) * (rank - low)
    return round(float(interp), 2)


def _in_period(dt: datetime, period: PeriodRange | None) -> bool:
    if period is None:
        return True
    d = dt.date()
    if period.start and d < period.start:
        return False
    if period.end and d > period.end:
        return False
    return True


def _compute_weeks(
    commits: list[CommitRecord], prs: list[PRRecord], period: PeriodRange | None
) -> tuple[float, str | None, str | None]:
    dates: list[date] = [c.committed_at.date() for c in commits] + [
        p.merged_at.date() for p in prs
    ]
    start = period.start if (period and period.start) else (min(dates) if dates else None)
    end = period.end if (period and period.end) else (max(dates) if dates else None)
    if not start or not end:
        return 1.0, None, None
    days = max((end - start).days + 1, 1)
    return round(max(days / 7.0, 1.0 / 7.0), 2), start.isoformat(), end.isoformat()


def summarize_slice(
    label: str,
    commits: list[CommitRecord],
    prs: list[PRRecord],
    period: PeriodRange | None = None,
) -> PeriodSummary:
    weeks, start_iso, end_iso = _compute_weeks(commits, prs, period)

    commit_count = len(commits)
    total_added = sum(c.added_lines for c in commits)
    total_deleted = sum(c.deleted_lines for c in commits)
    churned = sum(c.churned_lines for c in commits)
    churn_rate = (
        min(round((churned / total_added) * 100.0, 2), 100.0) if total_added > 0 else 0.0
    )
    hotfix_commits = sum(1 for c in commits if c.is_hotfix_or_revert)
    ai_commits = sum(1 for c in commits if c.is_ai_tagged)
    commit_sizes = [float(c.added_lines + c.deleted_lines) for c in commits]

    summary = PeriodSummary(
        label=label,
        start_date=start_iso,
        end_date=end_iso,
        weeks=weeks,
        commit_count=commit_count,
        commits_per_week=round(commit_count / weeks, 2) if commit_count else 0.0,
        active_contributors=len({c.author_id for c in commits}),
        total_added_lines=total_added,
        total_deleted_lines=total_deleted,
        churned_lines=churned,
        code_churn_rate_pct=churn_rate,
        hotfix_commit_rate_pct=(
            round((hotfix_commits / commit_count) * 100.0, 2) if commit_count else 0.0
        ),
        ai_tagged_commit_rate_pct=(
            round((ai_commits / commit_count) * 100.0, 2) if commit_count else 0.0
        ),
        commit_size_p50=percentile(commit_sizes, 50) or 0.0,
        commit_size_p90=percentile(commit_sizes, 90) or 0.0,
    )

    if prs:
        coding = [p.coding_hours for p in prs if p.coding_hours is not None]
        wait = [p.review_wait_hours for p in prs if p.review_wait_hours is not None]
        rev_cycle = [p.review_cycle_hours for p in prs if p.review_cycle_hours is not None]
        total_cycle = [p.total_cycle_hours for p in prs]
        sizes = [float(p.size) for p in prs]
        rounds = [float(p.review_rounds) for p in prs]

        summary.pr_count = len(prs)
        summary.prs_per_week = round(len(prs) / weeks, 2)
        summary.coding_hours_p50 = percentile(coding, 50)
        summary.coding_hours_p90 = percentile(coding, 90)
        summary.review_wait_hours_p50 = percentile(wait, 50)
        summary.review_wait_hours_p90 = percentile(wait, 90)
        summary.review_cycle_hours_p50 = percentile(rev_cycle, 50)
        summary.total_pr_cycle_hours_p50 = percentile(total_cycle, 50)
        summary.total_pr_cycle_hours_p90 = percentile(total_cycle, 90)
        summary.pr_size_p50 = percentile(sizes, 50)
        summary.pr_size_p90 = percentile(sizes, 90)
        summary.review_rounds_p50 = percentile(rounds, 50)
        summary.pr_hotfix_rate_pct = round(
            (sum(1 for p in prs if p.is_hotfix_or_revert) / len(prs)) * 100.0, 2
        )
        summary.ai_tagged_pr_rate_pct = round(
            (sum(1 for p in prs if p.is_ai_tagged) / len(prs)) * 100.0, 2
        )

    return summary


def _build_diagnostics(
    config: MetricsConfig,
    overall: PeriodSummary,
    baseline: PeriodSummary | None,
    current: PeriodSummary | None,
) -> list[str]:
    notes: list[str] = []

    if overall.code_churn_rate_pct >= 15.0:
        notes.append(
            f"14일 내 Code Churn이 {overall.code_churn_rate_pct}%로 높습니다. "
            "AI 생성 코드의 맥락 누락이나 사전 설계(Spec) 부족 여부를 점검하세요."
        )

    if overall.pr_size_p90 is not None and overall.pr_size_p90 > config.large_pr_threshold:
        notes.append(
            f"PR 크기 P90이 {overall.pr_size_p90:.0f}줄로 기준({config.large_pr_threshold}줄)을 초과합니다. "
            "작은 배치(Small Batch) 분할이 필요합니다."
        )

    if baseline and current:
        throughput_up = current.commits_per_week > baseline.commits_per_week or (
            current.prs_per_week > baseline.prs_per_week
        )
        churn_up = current.code_churn_rate_pct > baseline.code_churn_rate_pct + 2.0
        if throughput_up and churn_up:
            notes.append(
                "처리량은 증가했으나 Code Churn도 함께 상승했습니다. "
                "테스트 자동화·리뷰 체크리스트 등 품질 가드레일 보강을 권장합니다."
            )

        if (
            baseline.coding_hours_p50 is not None
            and current.coding_hours_p50 is not None
            and baseline.review_wait_hours_p50 is not None
            and current.review_wait_hours_p50 is not None
            and current.coding_hours_p50 < baseline.coding_hours_p50
            and current.review_wait_hours_p50 > baseline.review_wait_hours_p50
        ):
            notes.append(
                "AI 생산성 역설 패턴 감지: 코딩 시간(P50)은 줄었으나 리뷰 대기 시간(P50)이 늘었습니다. "
                "1차 AI 코드리뷰 도입 또는 PR 크기 축소를 검토하세요."
            )

    if not notes:
        notes.append("현재 구간에서 뚜렷한 품질 저하(Churn 급증·대형 PR 병목) 징후는 감지되지 않았습니다.")

    return notes


def analyze(
    config: MetricsConfig,
    commits: list[CommitRecord],
    prs: list[PRRecord],
    warnings: list[str] | None = None,
) -> AnalysisResult:
    overall = summarize_slice("Overall", commits, prs)

    baseline_summary: PeriodSummary | None = None
    current_summary: PeriodSummary | None = None

    if config.baseline and config.current:
        b_commits = [c for c in commits if _in_period(c.committed_at, config.baseline)]
        b_prs = [p for p in prs if _in_period(p.merged_at, config.baseline)]
        c_commits = [c for c in commits if _in_period(c.committed_at, config.current)]
        c_prs = [p for p in prs if _in_period(p.merged_at, config.current)]
        baseline_summary = summarize_slice("Baseline", b_commits, b_prs, config.baseline)
        current_summary = summarize_slice("Current", c_commits, c_prs, config.current)

    ai_commits = [c for c in commits if c.is_ai_tagged]
    non_ai_commits = [c for c in commits if not c.is_ai_tagged]
    ai_prs = [p for p in prs if p.is_ai_tagged]
    non_ai_prs = [p for p in prs if not p.is_ai_tagged]

    ai_cohort: PeriodSummary | None = None
    non_ai_cohort: PeriodSummary | None = None
    if (ai_commits and non_ai_commits) or (ai_prs and non_ai_prs):
        ai_cohort = summarize_slice("AI-Assisted", ai_commits, ai_prs)
        non_ai_cohort = summarize_slice("General", non_ai_commits, non_ai_prs)

    diagnostics = _build_diagnostics(config, overall, baseline_summary, current_summary)

    return AnalysisResult(
        project_name=config.project_name,
        vcs_mode="github" if prs else "git-only",
        churn_window_days=config.churn_window_days,
        overall=overall,
        baseline=baseline_summary,
        current=current_summary,
        ai_cohort=ai_cohort,
        non_ai_cohort=non_ai_cohort,
        warnings=list(warnings or []),
        diagnostics=diagnostics,
    )
