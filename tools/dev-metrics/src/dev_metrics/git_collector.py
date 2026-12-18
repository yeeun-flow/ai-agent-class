"""Local Git metadata & hunk-level Code Churn collector (zero source-code retention)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from fnmatch import fnmatch
import hashlib
from pathlib import Path
import re
import subprocess

from dev_metrics.config import MetricsConfig

_COMMIT_MARKER = "===DEV_METRICS_COMMIT==="
_BODY_END_MARKER = "===DEV_METRICS_BODY_END==="
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_DIFF_FILE_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")


@dataclass
class CommitRecord:
    sha: str
    committed_at: datetime
    author_id: str
    subject: str
    added_lines: int = 0
    deleted_lines: int = 0
    churned_lines: int = 0
    files_changed: int = 0
    is_hotfix_or_revert: bool = False
    is_ai_tagged: bool = False


@dataclass
class _AddedInterval:
    start: int
    end: int  # inclusive
    added_at: datetime


def _is_excluded(rel_path: str, patterns: list[str]) -> bool:
    norm = rel_path.replace("\\", "/")
    name = Path(norm).name
    for pat in patterns:
        if fnmatch(norm, pat) or fnmatch(name, pat):
            return True
        if pat.startswith("**/") and fnmatch(norm, pat[3:]):
            return True
    return False


def _anonymize(raw_author: str, enabled: bool) -> str:
    if not enabled:
        return raw_author.strip()
    digest = hashlib.sha256(raw_author.strip().lower().encode("utf-8")).hexdigest()[:10]
    return f"dev-{digest}"


def _consume_overlap(
    intervals: list[_AddedInterval], del_start: int, del_end: int
) -> tuple[int, list[_AddedInterval]]:
    """Return number of lines overlapping [del_start, del_end] and remaining intervals."""
    churned = 0
    remaining: list[_AddedInterval] = []
    for iv in intervals:
        ov_start = max(iv.start, del_start)
        ov_end = min(iv.end, del_end)
        if ov_start <= ov_end:
            churned += ov_end - ov_start + 1
            if iv.start < ov_start:
                remaining.append(_AddedInterval(iv.start, ov_start - 1, iv.added_at))
            if ov_end < iv.end:
                remaining.append(_AddedInterval(ov_end + 1, iv.end, iv.added_at))
        else:
            remaining.append(iv)
    return churned, remaining


def collect_git_commits(
    config: MetricsConfig,
    since: str | None = None,
    until: str | None = None,
) -> list[CommitRecord]:
    """Collect chronological non-merge commits with hunk-level Code Churn."""
    fmt = f"{_COMMIT_MARKER}%n%H%n%aI%n%an <%ae>%n%s%n%b%n{_BODY_END_MARKER}"
    cmd = [
        "git",
        "-C",
        str(config.repo_path),
        "log",
        "--reverse",
        "--no-merges",
        "--unified=0",
        "--no-color",
        f"--format={fmt}",
    ]
    if since:
        cmd.append(f"--since={since}")
    if until:
        cmd.append(f"--until={until}")
    cmd.append(config.main_branch)

    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git log failed ({proc.returncode}): {proc.stderr.strip()}")

    hotfix_re = re.compile(config.hotfix_pattern)
    ai_re = re.compile(config.git_trailer_regex)
    churn_window = timedelta(days=config.churn_window_days)

    active_added: dict[str, list[_AddedInterval]] = {}
    records: list[CommitRecord] = []

    raw_chunks = proc.stdout.split(f"{_COMMIT_MARKER}\n")
    for chunk in raw_chunks:
        if not chunk.strip():
            continue
        header_and_body, _, diff_text = chunk.partition(f"{_BODY_END_MARKER}")
        lines = header_and_body.splitlines()
        if len(lines) < 4:
            continue

        sha = lines[0].strip()
        committed_at = datetime.fromisoformat(lines[1].strip())
        author_id = _anonymize(lines[2], config.anonymize_authors)
        subject = lines[3].strip()
        body = "\n".join(lines[4:]).strip()
        full_msg = f"{subject}\n{body}"

        rec = CommitRecord(
            sha=sha,
            committed_at=committed_at,
            author_id=author_id,
            subject=subject,
            is_hotfix_or_revert=bool(hotfix_re.search(full_msg)),
            is_ai_tagged=bool(ai_re.search(full_msg)),
        )

        current_file: str | None = None
        current_excluded = False
        touched_files: set[str] = set()

        for dline in diff_text.splitlines():
            file_match = _DIFF_FILE_RE.match(dline)
            if file_match:
                current_file = file_match.group(2)
                current_excluded = _is_excluded(current_file, config.exclude_paths)
                if not current_excluded:
                    touched_files.add(current_file)
                continue

            if current_file is None or current_excluded:
                continue

            hunk_match = _HUNK_RE.match(dline)
            if not hunk_match:
                continue

            old_start = int(hunk_match.group(1))
            old_count = int(hunk_match.group(2)) if hunk_match.group(2) is not None else 1
            new_start = int(hunk_match.group(3))
            new_count = int(hunk_match.group(4)) if hunk_match.group(4) is not None else 1

            rec.added_lines += new_count
            rec.deleted_lines += old_count

            cutoff = committed_at - churn_window
            existing = [
                iv for iv in active_added.get(current_file, []) if iv.added_at >= cutoff
            ]

            if old_count > 0 and existing:
                churned, existing = _consume_overlap(
                    existing, old_start, old_start + old_count - 1
                )
                rec.churned_lines += churned

            if new_count > 0:
                existing.append(
                    _AddedInterval(
                        start=new_start,
                        end=new_start + new_count - 1,
                        added_at=committed_at,
                    )
                )

            active_added[current_file] = existing

        rec.files_changed = len(touched_files)
        records.append(rec)

    return records
