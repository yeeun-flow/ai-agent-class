"""CLI entry point for portable AI & engineering delivery metrics."""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import date
import json
from pathlib import Path
import sys

from dev_metrics.analyzer import analyze
from dev_metrics.config import PeriodRange, load_config
from dev_metrics.gh_collector import collect_github_prs
from dev_metrics.git_collector import collect_git_commits
from dev_metrics.reporter import render_markdown


_CONFIG_TEMPLATE = """# Portable AI & Delivery Metrics Configuration
[project]
name = "{name}"
repo_path = "."
vcs = "git-only"                # "git-only" | "github"
main_branch = "HEAD"
exclude_paths = [
  "*.lock",
  "package-lock.json",
  "pnpm-lock.yaml",
  "yarn.lock",
  "**/generated/**",
  "**/*.snap",
  "dist/**",
  "build/**",
]

[metrics]
churn_window_days = 14
hotfix_pattern = "(?i)(^|\\\\b)(hotfix|revert|rollback|fix/urgent)(\\\\b|:|/)"
large_pr_threshold = 600

[ai_detection]
pr_label = "ai-assisted"
pr_body_regex = "(?i)\\\\[x\\\\]\\\\s*ai"
git_trailer_regex = "(?i)(Co-Authored-By:.*(Claude|Copilot|Cursor|Gemini|Codex)|AI-Assisted:\\\\s*true)"

[periods]
baseline_start = ""
baseline_end = ""
current_start = ""
current_end = ""

[privacy]
anonymize_authors = true
"""


def _parse_period_arg(raw: str | None, label: str) -> PeriodRange | None:
    if not raw:
        return None
    parts = raw.split(":")
    if len(parts) != 2:
        raise ValueError(f"기간 형식은 YYYY-MM-DD:YYYY-MM-DD 이어야 합니다: {raw}")
    start = date.fromisoformat(parts[0]) if parts[0] else None
    end = date.fromisoformat(parts[1]) if parts[1] else None
    return PeriodRange(label=label, start=start, end=end)


def _cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.output).resolve()
    if target.exists() and not args.force:
        print(f"이미 파일이 존재합니다: {target} (--force로 덮어쓸 수 있습니다)", file=sys.stderr)
        return 1
    project_name = args.name or target.parent.name
    target.write_text(_CONFIG_TEMPLATE.format(name=project_name), encoding="utf-8")
    print(f"설정 파일 생성 완료: {target}")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    config_path = Path(args.config).resolve() if args.config else None
    repo_override = Path(args.repo).resolve() if args.repo else None
    config = load_config(config_path, repo_override=repo_override)

    if args.vcs:
        config = replace(config, vcs=args.vcs)
    if args.branch:
        config = replace(config, main_branch=args.branch)
    if args.baseline:
        config = replace(config, baseline=_parse_period_arg(args.baseline, "Baseline"))
    if args.current:
        config = replace(config, current=_parse_period_arg(args.current, "Current"))

    warnings: list[str] = []
    commits = collect_git_commits(config, since=args.since, until=args.until)
    prs, gh_warning = collect_github_prs(config, limit=args.pr_limit)
    if gh_warning:
        warnings.append(gh_warning)

    result = analyze(config, commits, prs, warnings=warnings)
    markdown = render_markdown(result)

    if args.out_md:
        out_md = Path(args.out_md).resolve()
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(markdown, encoding="utf-8")
        print(f"Markdown 리포트 저장: {out_md}", file=sys.stderr)
    else:
        print(markdown)

    if args.out_json:
        out_json = Path(args.out_json).resolve()
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"JSON 요약 저장: {out_json}", file=sys.stderr)

    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dev-metrics",
        description="Portable AI coding & software delivery metrics extractor",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a starter metrics.config.toml")
    p_init.add_argument("-o", "--output", default="metrics.config.toml")
    p_init.add_argument("--name", default=None, help="Project display name")
    p_init.add_argument("--force", action="store_true")
    p_init.set_defaults(func=_cmd_init)

    p_run = sub.add_parser("run", help="Extract metrics and generate report")
    p_run.add_argument("-c", "--config", default=None, help="Path to metrics.config.toml")
    p_run.add_argument("--repo", default=None, help="Target git repository path")
    p_run.add_argument("--vcs", choices=["git-only", "github"], default=None)
    p_run.add_argument("--branch", default=None, help="Target git branch/ref (default: HEAD)")
    p_run.add_argument("--since", default=None, help="git log --since filter (e.g. 2026-01-01)")
    p_run.add_argument("--until", default=None, help="git log --until filter")
    p_run.add_argument("--baseline", default=None, help="Before period YYYY-MM-DD:YYYY-MM-DD")
    p_run.add_argument("--current", default=None, help="After period YYYY-MM-DD:YYYY-MM-DD")
    p_run.add_argument("--pr-limit", type=int, default=100, help="Max merged PRs to fetch via gh")
    p_run.add_argument("--out-md", default=None, help="Write Markdown report to file")
    p_run.add_argument("--out-json", default=None, help="Write JSON summary to file")
    p_run.set_defaults(func=_cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
