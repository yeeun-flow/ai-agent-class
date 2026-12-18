"""Optional GitHub PR collector using the `gh` CLI (graceful fallback if unavailable)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import json
import re
import shutil
import subprocess

from dev_metrics.config import MetricsConfig


@dataclass
class PRRecord:
    number: int
    title: str
    created_at: datetime
    merged_at: datetime
    first_commit_at: datetime | None
    first_review_at: datetime | None
    additions: int
    deletions: int
    changed_files: int
    review_rounds: int
    is_hotfix_or_revert: bool
    is_ai_tagged: bool

    @property
    def size(self) -> int:
        return self.additions + self.deletions

    @property
    def coding_hours(self) -> float | None:
        if self.first_commit_at is None:
            return None
        delta = (self.created_at - self.first_commit_at).total_seconds() / 3600.0
        return max(delta, 0.0)

    @property
    def review_wait_hours(self) -> float | None:
        if self.first_review_at is None:
            return None
        delta = (self.first_review_at - self.created_at).total_seconds() / 3600.0
        return max(delta, 0.0)

    @property
    def review_cycle_hours(self) -> float | None:
        if self.first_review_at is None:
            return None
        delta = (self.merged_at - self.first_review_at).total_seconds() / 3600.0
        return max(delta, 0.0)

    @property
    def total_cycle_hours(self) -> float:
        delta = (self.merged_at - self.created_at).total_seconds() / 3600.0
        return max(delta, 0.0)


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def collect_github_prs(
    config: MetricsConfig,
    limit: int = 100,
) -> tuple[list[PRRecord], str | None]:
    """Collect merged PRs via `gh pr list`. Returns (records, warning_message)."""
    if config.vcs != "github":
        return [], None

    if shutil.which("gh") is None:
        return [], "`gh` CLI가 설치되어 있지 않아 git-only 모드로 실행했습니다."

    # Omit `commits` in bulk `gh pr list` to stay well below GitHub GraphQL's 500k node limit.
    fields = (
        "number,title,author,createdAt,mergedAt,additions,deletions,"
        "changedFiles,labels,body,reviews"
    )
    cmd = [
        "gh",
        "pr",
        "list",
        "--state",
        "merged",
        "--limit",
        str(limit),
        "--json",
        fields,
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(config.repo_path),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        return [], f"`gh pr list` 실행 실패로 git-only 모드로 전환했습니다: {proc.stderr.strip()}"

    raw_prs = json.loads(proc.stdout or "[]")
    hotfix_re = re.compile(config.hotfix_pattern)
    body_ai_re = re.compile(config.pr_body_regex)
    trailer_ai_re = re.compile(config.git_trailer_regex)

    records: list[PRRecord] = []
    for item in raw_prs:
        created_at = _parse_iso(item.get("createdAt"))
        merged_at = _parse_iso(item.get("mergedAt"))
        if not created_at or not merged_at:
            continue

        author_login = (item.get("author") or {}).get("login") or ""
        title = item.get("title") or ""
        body = item.get("body") or ""
        labels = [lbl.get("name", "") for lbl in (item.get("labels") or [])]

        commit_dates: list[datetime] = []
        commit_ai_hit = False
        for c in item.get("commits") or []:
            dt = _parse_iso(c.get("authoredDate") or c.get("committedDate"))
            if dt:
                commit_dates.append(dt)
            msg = f"{c.get('messageHeadline', '')}\n{c.get('messageBody', '')}"
            if trailer_ai_re.search(msg):
                commit_ai_hit = True

        first_commit_at = min(commit_dates) if commit_dates else None

        non_author_reviews: list[datetime] = []
        for rev in item.get("reviews") or []:
            rev_author = (rev.get("author") or {}).get("login") or ""
            if rev_author and rev_author == author_login:
                continue
            dt = _parse_iso(rev.get("submittedAt"))
            if dt:
                non_author_reviews.append(dt)

        first_review_at = min(non_author_reviews) if non_author_reviews else None
        is_ai_tagged = (
            config.pr_label in labels
            or bool(body_ai_re.search(body))
            or commit_ai_hit
        )
        is_hotfix = bool(hotfix_re.search(f"{title}\n{' '.join(labels)}"))

        records.append(
            PRRecord(
                number=int(item["number"]),
                title=title,
                created_at=created_at,
                merged_at=merged_at,
                first_commit_at=first_commit_at,
                first_review_at=first_review_at,
                additions=int(item.get("additions") or 0),
                deletions=int(item.get("deletions") or 0),
                changed_files=int(item.get("changedFiles") or 0),
                review_rounds=len(non_author_reviews),
                is_hotfix_or_revert=is_hotfix,
                is_ai_tagged=is_ai_tagged,
            )
        )

    return records, None
