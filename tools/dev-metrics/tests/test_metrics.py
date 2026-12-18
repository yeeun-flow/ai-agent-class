"""Unit and integration tests for dev-metrics (stdlib unittest only)."""

from __future__ import annotations

from datetime import date, datetime, timezone
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from dev_metrics.analyzer import analyze, percentile
from dev_metrics.config import MetricsConfig, PeriodRange, load_config
from dev_metrics.gh_collector import PRRecord
from dev_metrics.git_collector import collect_git_commits
from dev_metrics.reporter import render_markdown


def _git(repo: Path, *args: str, date_iso: str | None = None) -> None:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Tester")
    env.setdefault("GIT_AUTHOR_EMAIL", "tester@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Tester")
    env.setdefault("GIT_COMMITTER_EMAIL", "tester@example.com")
    if date_iso:
        env["GIT_AUTHOR_DATE"] = date_iso
        env["GIT_COMMITTER_DATE"] = date_iso
    subprocess.run(
        ["git", "-C", str(repo), *args],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


class DevMetricsTests(unittest.TestCase):
    def test_percentile_interpolation(self) -> None:
        self.assertEqual(percentile([10.0, 20.0, 30.0, 40.0], 50), 25.0)
        self.assertEqual(percentile([10.0, 20.0, 30.0, 40.0], 90), 37.0)
        self.assertIsNone(percentile([], 50))

    def test_git_churn_exclusions_and_periods(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            _git(repo, "init")
            _git(repo, "checkout", "-b", "main")

            # Commit 1 (Baseline): add 4 lines to app.py + 5 lines to package-lock.json (excluded)
            (repo / "app.py").write_text("a = 1\nb = 2\nc = 3\nd = 4\n", encoding="utf-8")
            (repo / "package-lock.json").write_text("1\n2\n3\n4\n5\n", encoding="utf-8")
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: initial app", date_iso="2026-01-10T10:00:00+09:00")

            # Commit 2 (Baseline, 30 days later -> outside 14d churn window): modify line 1
            (repo / "app.py").write_text("a = 10\nb = 2\nc = 3\nd = 4\n", encoding="utf-8")
            _git(repo, "add", "app.py")
            _git(repo, "commit", "-m", "refactor: update a", date_iso="2026-02-10T10:00:00+09:00")

            # Commit 3 (Current, AI-tagged): add 2 new lines
            (repo / "app.py").write_text(
                "a = 10\nb = 2\nc = 3\nd = 4\ne = 5\nf = 6\n", encoding="utf-8"
            )
            _git(repo, "add", "app.py")
            _git(
                repo,
                "commit",
                "-m",
                "feat: add e and f\n\nCo-Authored-By: Claude <noreply@anthropic.com>",
                date_iso="2026-04-05T10:00:00+09:00",
            )

            # Commit 4 (Current, 3 days later -> inside 14d churn window + hotfix): overwrite e and f
            (repo / "app.py").write_text(
                "a = 10\nb = 2\nc = 3\nd = 4\ne = 50\nf = 60\n", encoding="utf-8"
            )
            _git(repo, "add", "app.py")
            _git(
                repo,
                "commit",
                "-m",
                "hotfix: fix e and f values",
                date_iso="2026-04-08T10:00:00+09:00",
            )

            cfg = MetricsConfig(
                project_name="demo-repo",
                repo_path=repo,
                main_branch="main",
                churn_window_days=14,
                baseline=PeriodRange("Baseline", date(2026, 1, 1), date(2026, 3, 31)),
                current=PeriodRange("Current", date(2026, 4, 1), date(2026, 4, 30)),
            )

            commits = collect_git_commits(cfg)
            self.assertEqual(len(commits), 4)

            # Lockfile must be excluded: commit 1 added only 4 lines from app.py
            self.assertEqual(commits[0].added_lines, 4)
            self.assertEqual(commits[0].files_changed, 1)

            # Commit 2 is 31 days after commit 1 -> 0 churn
            self.assertEqual(commits[1].churned_lines, 0)

            # Commit 3 is AI-tagged
            self.assertTrue(commits[2].is_ai_tagged)

            # Commit 4 overwrites 2 lines added 3 days earlier -> 2 churned lines & hotfix
            self.assertEqual(commits[3].churned_lines, 2)
            self.assertTrue(commits[3].is_hotfix_or_revert)

            # Anonymized author
            self.assertTrue(commits[0].author_id.startswith("dev-"))

            result = analyze(cfg, commits, prs=[])
            self.assertIsNotNone(result.baseline)
            self.assertIsNotNone(result.current)
            assert result.baseline is not None and result.current is not None
            self.assertEqual(result.baseline.code_churn_rate_pct, 0.0)
            self.assertGreater(result.current.code_churn_rate_pct, 0.0)

            md = render_markdown(result)
            self.assertIn("Before / After 기간 비교", md)
            self.assertIn("AI-Assisted vs General 코호트 비교", md)

    def test_pr_paradox_diagnostic(self) -> None:
        cfg = MetricsConfig(
            project_name="pr-demo",
            baseline=PeriodRange("Baseline", date(2026, 1, 1), date(2026, 3, 31)),
            current=PeriodRange("Current", date(2026, 4, 1), date(2026, 6, 30)),
        )
        prs = [
            PRRecord(
                number=1,
                title="feat: baseline",
                created_at=datetime(2026, 2, 1, 10, 0, tzinfo=timezone.utc),
                merged_at=datetime(2026, 2, 1, 14, 0, tzinfo=timezone.utc),
                first_commit_at=datetime(2026, 2, 1, 2, 0, tzinfo=timezone.utc),  # 8h coding
                first_review_at=datetime(2026, 2, 1, 11, 0, tzinfo=timezone.utc),  # 1h wait
                additions=100,
                deletions=20,
                changed_files=3,
                review_rounds=1,
                is_hotfix_or_revert=False,
                is_ai_tagged=False,
            ),
            PRRecord(
                number=2,
                title="feat: ai assisted",
                created_at=datetime(2026, 5, 1, 10, 0, tzinfo=timezone.utc),
                merged_at=datetime(2026, 5, 1, 20, 0, tzinfo=timezone.utc),
                first_commit_at=datetime(2026, 5, 1, 8, 0, tzinfo=timezone.utc),  # 2h coding (faster)
                first_review_at=datetime(2026, 5, 1, 16, 0, tzinfo=timezone.utc),  # 6h wait (slower)
                additions=500,
                deletions=200,
                changed_files=12,
                review_rounds=3,
                is_hotfix_or_revert=False,
                is_ai_tagged=True,
            ),
        ]
        result = analyze(cfg, commits=[], prs=prs)
        joined = "\n".join(result.diagnostics)
        self.assertIn("AI 생산성 역설", joined)
        self.assertIn("PR 크기 P90", joined)

    def test_load_example_config(self) -> None:
        example = Path(__file__).resolve().parents[1] / "metrics.config.example.toml"
        cfg = load_config(example)
        self.assertEqual(cfg.churn_window_days, 14)
        self.assertTrue(cfg.anonymize_authors)


if __name__ == "__main__":
    unittest.main()
