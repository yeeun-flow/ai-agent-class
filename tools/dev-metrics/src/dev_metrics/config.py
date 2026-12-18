"""Configuration loader for dev-metrics (pure Python stdlib tomllib)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
import tomllib


DEFAULT_EXCLUDE_PATHS = [
    "*.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "**/generated/**",
    "**/*.snap",
    "dist/**",
    "build/**",
]


@dataclass(frozen=True)
class PeriodRange:
    label: str
    start: date | None
    end: date | None

    @property
    def is_bounded(self) -> bool:
        return self.start is not None or self.end is not None


@dataclass(frozen=True)
class MetricsConfig:
    project_name: str = "repository"
    repo_path: Path = Path(".")
    vcs: str = "git-only"  # "git-only" | "github"
    main_branch: str = "HEAD"
    exclude_paths: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDE_PATHS))

    churn_window_days: int = 14
    hotfix_pattern: str = r"(?i)(^|\b)(hotfix|revert|rollback|fix/urgent)(\b|:|/)"
    large_pr_threshold: int = 600

    pr_label: str = "ai-assisted"
    pr_body_regex: str = r"(?i)\[x\]\s*ai"
    git_trailer_regex: str = (
        r"(?i)(Co-Authored-By:.*(Claude|Copilot|Cursor|Gemini|Codex)|AI-Assisted:\s*true)"
    )

    baseline: PeriodRange | None = None
    current: PeriodRange | None = None
    anonymize_authors: bool = True


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return date.fromisoformat(value.strip())


def load_config(config_path: Path | None, repo_override: Path | None = None) -> MetricsConfig:
    """Load TOML config if provided, otherwise return sensible defaults."""
    raw: dict = {}
    base_dir = Path.cwd()

    if config_path is not None:
        raw = tomllib.loads(config_path.read_text(encoding="utf-8"))
        base_dir = config_path.resolve().parent

    project = raw.get("project", {})
    metrics = raw.get("metrics", {})
    ai_det = raw.get("ai_detection", {})
    periods = raw.get("periods", {})
    privacy = raw.get("privacy", {})

    if repo_override is not None:
        repo_path = repo_override.resolve()
    else:
        configured_repo = Path(project.get("repo_path", "."))
        repo_path = (
            configured_repo
            if configured_repo.is_absolute()
            else (base_dir / configured_repo).resolve()
        )

    b_start = _parse_date(periods.get("baseline_start"))
    b_end = _parse_date(periods.get("baseline_end"))
    c_start = _parse_date(periods.get("current_start"))
    c_end = _parse_date(periods.get("current_end"))

    baseline = (
        PeriodRange("Baseline", b_start, b_end) if (b_start or b_end) else None
    )
    current = (
        PeriodRange("Current", c_start, c_end) if (c_start or c_end) else None
    )

    return MetricsConfig(
        project_name=project.get("name") or repo_path.name,
        repo_path=repo_path,
        vcs=project.get("vcs", "git-only"),
        main_branch=project.get("main_branch", "HEAD"),
        exclude_paths=list(project.get("exclude_paths", DEFAULT_EXCLUDE_PATHS)),
        churn_window_days=int(metrics.get("churn_window_days", 14)),
        hotfix_pattern=metrics.get(
            "hotfix_pattern",
            r"(?i)(^|\b)(hotfix|revert|rollback|fix/urgent)(\b|:|/)",
        ),
        large_pr_threshold=int(metrics.get("large_pr_threshold", 600)),
        pr_label=ai_det.get("pr_label", "ai-assisted"),
        pr_body_regex=ai_det.get("pr_body_regex", r"(?i)\[x\]\s*ai"),
        git_trailer_regex=ai_det.get(
            "git_trailer_regex",
            r"(?i)(Co-Authored-By:.*(Claude|Copilot|Cursor|Gemini|Codex)|AI-Assisted:\s*true)",
        ),
        baseline=baseline,
        current=current,
        anonymize_authors=bool(privacy.get("anonymize_authors", True)),
    )
