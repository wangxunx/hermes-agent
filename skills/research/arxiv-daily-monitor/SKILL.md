---
name: arxiv-daily-monitor
description: Daily arXiv monitoring and conditional paper search. Filter by category, keyword, author, date window, and count. Generate per-paper analysis with core ideas, novelty, and deep-read recommendation score.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [Research, Arxiv, Monitoring, Literature-Review, Paper-Search]
    related_skills: [arxiv]
prerequisites:
  commands: [python3]
---

# arXiv Daily Monitor

This skill is designed for two workflows:

1. Daily scheduled monitoring for new papers in selected arXiv categories.
2. On-demand paper search with user-defined filters.

The helper script returns structured metadata, and then you perform paper-level analysis and recommendation scoring.

## Files

- Script: `scripts/arxiv_watch.py`

## Quick Start

### 1) Daily monitoring by category (with optional author/keyword)

```bash
python3 scripts/arxiv_watch.py \
  --category cs.LG,cs.CL \
  --author "Yann LeCun" \
  --max 20 \
  --days 1 \
  --sort date \
  --state-file .arxiv_seen_ids.json \
  --mark-seen \
  --json
```

### 2) On-demand conditional search

```bash
python3 scripts/arxiv_watch.py \
  --keyword "multimodal reasoning" \
  --author "Andrej Karpathy" \
  --from-date 2026-04-01 \
  --to-date 2026-04-23 \
  --max 15 \
  --sort relevance \
  --json
```

### 3) Category-only latest papers

```bash
python3 scripts/arxiv_watch.py --category cs.AI --days 1 --max 10 --sort date
```

## Script Parameters

| Argument | Description |
|---|---|
| `--category` | Comma-separated arXiv categories, e.g. `cs.AI,cs.LG` |
| `--keyword` | Free-text query in all fields |
| `--author` | Author filter |
| `--max` | Number of returned papers |
| `--sort` | `date`, `updated`, or `relevance` |
| `--days` | Keep papers published in the last N days |
| `--from-date` | Start date (`YYYY-MM-DD`) |
| `--to-date` | End date (`YYYY-MM-DD`) |
| `--state-file` | JSON file storing seen arXiv IDs for incremental daily runs |
| `--mark-seen` | Save current result IDs into state file |
| `--json` | Print JSON output |

Date filtering behavior:
- If `--from-date/--to-date` are set, that explicit date range is used.
- Otherwise, if `--days` is set, the range is `[today - days + 1, today]` in UTC.

## Daily Scheduling

### Linux/macOS (cron)

```bash
crontab -e
```

Add a daily job (08:00):

```cron
0 8 * * * cd /path/to/hermes-agent/skills/research/arxiv-daily-monitor && python3 scripts/arxiv_watch.py --category cs.AI,cs.LG --max 30 --days 1 --sort date --state-file .arxiv_seen_ids.json --mark-seen --json > daily_arxiv.json
```

### Windows (Task Scheduler)

Use a daily trigger and run:

```powershell
cd C:\path\to\hermes-agent\skills\research\arxiv-daily-monitor
python scripts\arxiv_watch.py --category cs.AI,cs.LG --max 30 --days 1 --sort date --state-file .arxiv_seen_ids.json --mark-seen --json > daily_arxiv.json
```

## Analysis Output Template

After retrieving papers, analyze each paper and produce:

1. Title and arXiv ID
2. Core idea (2-4 sentences)
3. Main innovations (bullet points)
4. Why it matters (impact/usefulness)
5. Deep-read recommendation score (1-10) with short reason
6. Potential caveats or risks

Recommended score rubric:

- 9-10: Highly relevant and likely high impact
- 7-8: Strong and useful, worth reading soon
- 5-6: Moderate relevance, skim first
- 1-4: Low relevance for current goals

## Suggested Agent Workflow

1. Ask user for filters: category, keyword, author, time range, max count.
2. Run `scripts/arxiv_watch.py` with **all relevant flags made explicit**. Never omit `--sort` or date-related flags — default behavior differs across environments.
   - "最新论文 / latest papers" → always add `--sort date --days 3` (or `--days N` if user specifies a range).
   - "按关键词/作者搜索" → use `--sort relevance`, omit `--days` unless user specifies.
   - Always pass `--max` explicitly; never rely on the default.
3. Echo the exact command you ran so the user can reproduce it.
4. If needed, fetch full abstract page: `https://arxiv.org/abs/{id}`.
5. Produce structured analysis report and ranking.

> **Cross-platform consistency note**: The working directory differs between CLI and messaging platforms (e.g., Feishu, Telegram). Always use absolute paths for `--state-file` when running from a messaging gateway, or omit it entirely to avoid stale seen-ID files in unexpected locations.

## Common Categories

| Category | Field |
|---|---|
| `cs.AI` | Artificial Intelligence |
| `cs.CL` | Computation and Language |
| `cs.CV` | Computer Vision |
| `cs.LG` | Machine Learning |
| `stat.ML` | Statistical Machine Learning |

Full taxonomy: https://arxiv.org/category_taxonomy

## Notes

- arXiv API returns Atom XML and has gentle rate limits; avoid aggressive loops.
- Use `--state-file` + `--mark-seen` for true daily incremental monitoring.
- This skill focuses on metadata and abstract-level analysis. For full PDF extraction, combine with document-reading skills.
