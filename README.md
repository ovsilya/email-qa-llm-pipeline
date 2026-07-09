# LLM-Powered Email QA Pipeline (AWS Bedrock)

Production-scale email quality-assurance system that ingests raw `.eml` marketing and lifecycle emails from AWS S3, analyzes each message with Claude Sonnet on AWS Bedrock, and automatically flags **15 distinct issue types** (compliance, personalization, structural, and technical) — with a full ground-truth evaluation harness producing per-issue precision/recall reports.

Built for a client engagement with **a major North American audio-entertainment / satellite-radio company**, where manual QA could not scale to tens of thousands of templated emails per campaign cycle.

## Overview

- **Input:** 10k–40k+ raw `.eml` files stored in batch-organized S3 prefixes
- **Engine:** AWS Bedrock (`us.anthropic.claude-sonnet-4-20250514-v1:0`) with extended thinking, invoked through a versioned prompt template (`detection_prompt_v5.txt`)
- **Output:** strict-schema JSON (15 boolean flags per email) → per-batch CSVs → ground-truth comparison → precision/recall reports and Markdown summaries
- **Key decision:** the system was deliberately migrated from a hybrid regex + LLM architecture to **pure LLM-only detection** after regex rules coupled to legacy template IDs began overriding correct model outputs on newer templates (see `docs/WHY_REGEX_POST_PROCESSING.md` and `docs/ROOT_CAUSE_ANALYSIS.md`)

## Architecture

```mermaid
flowchart LR
    S3[("S3 bucket<br/>.eml batches")] --> P["MIME / HTML parsing<br/>(headers, body, links)"]
    P --> PR["Versioned prompt v5<br/>+ full email content"]
    PR --> W["Parallel Bedrock workers<br/>(ThreadPool, rate-limit aware)"]
    W --> V["Strict JSON validation<br/>15 boolean flags<br/>retry + exponential backoff"]
    V --> C["Checkpointing<br/>progress.json / --resume"]
    C --> CSV["Per-batch CSVs<br/>+ severity weighting"]
    CSV --> GT["Ground-truth evaluation<br/>(pandas merge)"]
    GT --> R["Per-issue precision / recall<br/>reports + batch summaries"]
```

## Key Engineering Highlights

- **Scale:** processed 40k+ emails (10k validation set + ~40k production batches) through Bedrock with a configurable parallel worker pool
- **Checkpoint / resume:** `progress.json` tracks per-batch, per-email completion; `--resume` safely restarts multi-hour runs after failures or rate-limit events
- **Resilience:** retry with exponential backoff around Bedrock invocation, S3 access, and JSON parsing; `--verify` pre-flight mode validates S3 layout and permissions before committing to a long run
- **Versioned prompt engineering:** externalized prompt template (v5) with formal definitions for all 15 issues, few-shot examples, edge-case rules (e.g., free trials are *not* offers), and base64-redirect decoding guidance
- **15-issue taxonomy:** missing subject / from / header / hero / footer, personalization failures, missing offer, missing phone or unsubscribe link, broken links, missing UTM parameters, base64-obfuscated redirects, and more
- **Evaluation harness:** ground-truth comparison with per-issue precision/recall, S3-vs-GT reconciliation (`missing_in_s3` handling), batch aggregation, and failure-analysis tooling to drill into mismatches
- **Operational modes:** verify-only, full batch with resume, single-batch debug, and limited smoke-test runs

## Tech Stack

| Layer | Technology |
|-------|------------|
| Language | Python 3 (type hints, `pathlib`, `concurrent.futures`) |
| LLM inference | AWS Bedrock — Claude Sonnet 4, `us-east-1`, `max_tokens: 4096`, thinking budget 1024 |
| Cloud storage | AWS S3 via `boto3` (paginated listing, batch-organized prefixes) |
| Data processing | `pandas` for results merging, GT evaluation, aggregation |
| Email parsing | stdlib `email` / MIME parsing, BeautifulSoup for HTML extraction |
| Prompting | External versioned template (`scripts/detection_prompt_v5.txt`) |
| Progress / UX | `tqdm`, JSON checkpoints, Markdown + CSV reports |

## Repository Structure

```
email-qa-llm-pipeline/
├── README.md
├── ARCHITECTURE.md              # Detailed architecture, data-flow and sequence diagrams
├── SCRIPTS_DOCUMENTATION.md     # Script-level technical documentation
├── requirements.txt
├── .env.example
├── docs/                        # Deep-dive design docs
│   ├── EMAIL_QA_SYSTEM_BREAKDOWN.md
│   ├── LLM_PROCESSING_DETAILED.md
│   ├── LLM_MODEL_CONFIGURATION.md
│   ├── LLM_PARAMETERS_JUSTIFICATION.md
│   ├── ISSUE_DETECTION_METHODS.md
│   ├── BASELINE_DETECTION_ANALYSIS.md
│   ├── WHY_REGEX_POST_PROCESSING.md
│   ├── ROOT_CAUSE_ANALYSIS.md
│   ├── OUTPUT_FORMAT_COMPARISON.md
│   └── BATCH_PROCESSING_GUIDE.md
└── scripts/
    ├── email_qa_system.py       # Main orchestrator: S3 → Bedrock → CSV
    ├── detection_prompt_v5.txt  # Versioned detection prompt (15 issue types)
    ├── config.py                # Region, model ID, bucket/prefix, shared constants
    ├── prompt_utils.py          # Prompt template loading + formatting
    ├── batch_utils.py           # Batch grouping, verification, checkpointing
    ├── baseline_detection.py    # Parsing utilities + deterministic baseline detector
    ├── reporting.py             # CSV / Markdown report generation
    ├── compare_results_with_gt.py   # Per-issue precision/recall vs ground truth
    ├── combine_batch_results.py     # Merge batch CSVs into one corpus
    ├── generate_batch_summary.py    # Consolidated cross-batch summary tables
    ├── evaluate_new_batches.py      # Auto-detect and evaluate new result batches
    ├── count_s3_emails*.py          # S3 vs GT reconciliation
    ├── find_problematic_emails.py   # Failure-mode drill-down
    ├── analyze_email_differences.py # Structural diffing of good vs bad emails
    └── count_prompt_tokens*.py      # Prompt token budgeting
```

## How to Run

> Requires an AWS account with Bedrock model access and an S3 bucket of `.eml` files. No credentials are stored in this repo — boto3 uses the standard AWS credential chain (env vars, `~/.aws/credentials`, or an instance/notebook role).

```bash
# 1. Install dependencies
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

# 2. Configure AWS credentials (see .env.example) and edit scripts/config.py
#    (bucket name, prefix, region, model ID)

# 3. Pre-flight: verify S3 layout and access without invoking the LLM
python scripts/email_qa_system.py --batch-mode --verify --bucket email-qa-data --prefix emails_50k/

# 4. Smoke test on a small sample
python scripts/email_qa_system.py --limit 10

# 5. Full batch run with checkpoint/resume
python scripts/email_qa_system.py --batch-mode --resume --workers 3

# 6. Debug a single batch
python scripts/email_qa_system.py --batch-mode --single-batch Batch_31

# 7. Evaluate against ground truth
python scripts/compare_results_with_gt.py
python scripts/generate_batch_summary.py
```

## Representative Results

| Metric | Value |
|--------|-------|
| Emails processed | 40k+ across batched runs |
| Issue types detected | 15 |
| Overall accuracy (early batches) | 92–96% |
| Critical flags (unsubscribe, from-header, header block) | ~100% precision/recall |
| Structural flags on later batches | 80–100% precision/recall despite GT label drift |

A recurring finding: on later batches the LLM was frequently *stricter than the ground truth* (e.g., flagging templating code leaking into subject lines), so the evaluation harness reports per-issue precision/recall alongside global accuracy to keep metrics honest.

## Note

This is a sanitized portfolio version of a production system built during a client engagement at TELUS Digital. All client identifiers, customer data, credentials, and proprietary content have been removed or replaced with placeholders; metrics are representative.
