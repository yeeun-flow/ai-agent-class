# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

`ai-agent-class` — a learning and tooling repository for building AI agents and measuring AI-assisted engineering productivity.

## Repository Structure

```
ai-agent-class/
├── CLAUDE.md
├── .claude/                 # Project-level Claude configuration
└── tools/
    └── dev-metrics/         # Portable AI & engineering delivery metrics CLI (Python 3.11+ stdlib only)
```

## Tools

- `tools/dev-metrics`: Run `PYTHONPATH=tools/dev-metrics/src python3 -m dev_metrics run --repo <path>` to generate a Markdown/JSON report (throughput, cycle time, 14-day Code Churn, hotfix/revert rate, Before/After & AI cohort comparison).
- Tests: `PYTHONPATH=tools/dev-metrics/src python3 -m unittest discover -s tools/dev-metrics/tests -v`
