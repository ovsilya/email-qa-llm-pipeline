# Scripts Documentation

This document provides a comprehensive overview of all scripts in the `scripts/` directory that are tracked in version control.

## Table of Contents

1. [Core Detection Scripts](#core-detection-scripts)
2. [Validation & Comparison Scripts](#validation--comparison-scripts)
3. [Batch Processing & Utilities](#batch-processing--utilities)
4. [Analysis & Reporting Scripts](#analysis--reporting-scripts)
5. [Configuration & Helper Scripts](#configuration--helper-scripts)
6. [Token Counting Scripts](#token-counting-scripts)

---

## Core Detection Scripts

### `email_qa_system.py`

**Purpose**: Main LLM-based email quality assurance system using AWS Bedrock (Claude 4 Sonnet) to detect 15 types of email issues.

**Key Features**:
- Detects 15 issue types using pure LLM approach (no regex fallback)
- Processes emails from S3 bucket (`s3://email-qa-data/`)
- Supports batch processing with resume capability
- Single-batch processing mode for testing
- Parallel processing with configurable workers
- Robust error handling with retry logic for JSON parsing
- Progress tracking and checkpointing

**Issue Types Detected**:
1. `no_subject` - Missing email subject
2. `no_from` - Missing sender address
3. `no_header` - Missing header block (content code: COV.WEL.T00.F1.*)
4. `no_hero` - Missing hero block (content code: COV.WEL.T[0-9]{2,}.G1.*)
5. `no_body` - Missing body block (content code: COV.WEL.T[0-9]{2,}.(H1|I1|J1|K1).*)
6. `no_view_online` - Missing "view online" link (content code: COV.WEL.T[0-9]{2,}.A1.*)
7. `no_footer` - Missing footer block (content code: COV.WEL.T00.(W1|X1|Y1).*)
8. `no_first_name` - Missing personalization (first name)
9. `no_offer` - Missing promotional offer (excludes free trials)
10. `no_phone_number` - Missing customer service phone number
11. `no_unsub_link` - Missing unsubscribe link
12. `has_broken_links` - Contains broken/non-functional links
13. `no_utm` - Missing UTM tracking parameters
14. `no_required_utm` - Missing required UTM parameters (utm_source, utm_medium, utm_campaign)
15. `has_base64_redirect` - Contains base64-encoded redirect URLs

**Usage**:
```bash
# Process all emails from S3
python scripts/email_qa_system.py

# Process single batch (for testing)
python scripts/email_qa_system.py --single-batch Batch_31

# Custom output directory
python scripts/email_qa_system.py --output-dir /path/to/results

# Limit number of emails processed
python scripts/email_qa_system.py --limit 100

# Custom prompt file
python scripts/email_qa_system.py --prompt detection_prompt_v5.txt

# Adjust parallel workers
python scripts/email_qa_system.py --workers 10
```

**Inputs**:
- S3 bucket: `s3://email-qa-data/` (configurable via `config.py`)
- Prompt template: `detection_prompt_v5.txt` (default, configurable via `--prompt`)
- AWS credentials: Must be configured for Bedrock access

**Outputs**:
- CSV file: `genai_detection_results.csv` (or `genai_detection_results_{batch_name}.csv` for single batch)
- Markdown summary: `genai_detection_summary.md`
- Progress file: `progress.json` (for resume capability)

**Dependencies**:
- `baseline_detection.py` - Email parsing utilities
- `prompt_utils.py` - Prompt loading and formatting
- `batch_utils.py` - Batch processing utilities
- `reporting.py` - Output generation
- `config.py` - Configuration constants

---

### `baseline_detection.py`

**Purpose**: Legacy regex-based email detection system. Currently used only for:
- Email parsing utilities (`parse_eml_content`, `extract_html_content`, `fetch_file`, `list_files`)
- Issue weights for severity calculation
- Weighted severity calculation function

**Note**: The regex-based detection functions (`detect_email_blocks`) are no longer used in the main pipeline. All issue detection is now handled by the LLM in `email_qa_system.py`.

**Key Functions**:
- `parse_eml_content()` - Parse raw .eml file content
- `extract_html_content()` - Extract HTML from email message
- `fetch_file()` - Download file from S3
- `list_files()` - List files in S3 bucket
- `calculate_weighted_severity()` - Calculate weighted severity score based on issue weights

**Usage**: Not run directly. Imported as a utility module by other scripts.

**Dependencies**: 
- `config.py` - Configuration constants
- `boto3` - AWS S3 client

---

## Validation & Comparison Scripts

### `compare_results_with_gt.py`

**Purpose**: Compare LLM detection results against ground truth (GT) CSV file and calculate accuracy metrics.

**Key Features**:
- Joins LLM results with GT data by email filename
- Calculates precision, recall, and overall accuracy for each issue type
- Generates detailed comparison reports
- Supports batch mode for processing multiple CSV files
- Outputs both console summary and text report files

**Usage**:
```bash
# Compare single CSV file with GT
python scripts/compare_results_with_gt.py genai_detection_results_Batch_31.csv 50kGT_names.csv

# Batch mode: process all CSV files in a directory
python scripts/compare_results_with_gt.py --batch genai_results_batches_40k/LLM_results 50kGT_names.csv reports_results

# Custom output directory
python scripts/compare_results_with_gt.py --batch /path/to/batches GT.csv /path/to/reports
```

**Inputs**:
- LLM results CSV file (or directory for batch mode)
- Ground truth CSV file (must contain `Emails` or `Email` column and `Issues` column)
- Optional: Reports output directory

**Outputs**:
- Text report file: `{batch_name}_vs_GT_report.txt`
- Console summary with accuracy metrics

**Metrics Calculated**:
- Overall accuracy (percentage of emails correctly classified as having/not having issues)
- Per-issue precision and recall
- False positive and false negative counts
- Issue-specific accuracy breakdowns

---

### `count_s3_emails_simple.py`

**Purpose**: Validate emails in S3 bucket against ground truth CSV file and add `missing_in_s3` column to GT CSV.

**Key Features**:
- Scans S3 bucket for .eml files
- Compares with emails listed in GT CSV
- Adds `missing_in_s3` column (TRUE/FALSE) to GT CSV
- Supports both 50k and 10k datasets
- Provides detailed statistics and breakdown by subfolder

**Usage**:
```bash
# Run in SageMaker notebook (modify PREFIX and GT_CSV_FILE in script)
python scripts/count_s3_emails_simple.py
```

**Configuration** (edit in script):
```python
# For 50k dataset:
PREFIX = "emails_50k/"
GT_CSV_FILE = "50kGT_names.csv"

# For 10k dataset:
PREFIX = "emails_10k/test_set/"
GT_CSV_FILE = "10kGT.csv"
```

**Inputs**:
- S3 bucket: `s3://email-qa-data/` (configurable)
- Ground truth CSV file (must contain email column: `Emails`, `Email`, `email`, `file_name`, etc.)

**Outputs**:
- Updated GT CSV file with `missing_in_s3` column added
- Console output with verification statistics

**Statistics Provided**:
- Total emails in CSV vs S3
- Missing emails count and percentage
- Extra emails in S3 (not in CSV)
- Breakdown by subfolder
- Sample lists of missing/extra emails

---

## Batch Processing & Utilities

### `batch_utils.py`

**Purpose**: Utility functions for batch processing, progress tracking, and resume capability.

**Key Functions**:
- `organize_emails_by_batch()` - Organize S3 email keys by batch folder structure
- `load_progress()` - Load progress tracking data from JSON file
- `save_progress()` - Save progress tracking data to JSON file
- `verify_s3_access()` - Verify S3 access and batch structure before processing
- `process_batch()` - Process a single batch of emails with progress tracking

**Usage**: Not run directly. Imported as a utility module by `email_qa_system.py`.

**Features**:
- Resume capability: Skip already processed emails
- Progress checkpointing: Save progress after each batch
- S3 verification: Pre-flight check before long runs
- Batch organization: Automatically groups emails by S3 folder structure

---

### `combine_batch_results.py`

**Purpose**: Combine all individual batch result CSV files into a single combined CSV file.

**Key Features**:
- Adds `batch` column before `file_name` column
- Adds `prompt` column at the end with prompt label based on batch number
- Handles prompt label assignment based on batch ranges:
  - Batches 1,10,11,12,13 → "wrong_offer"
  - Batches 2,3,14-34 → "correct offer, wrong HTML"
  - Batches 4-9,35-40,48-50 → "modified HTML tracking"

**Usage**:
```bash
python scripts/combine_batch_results.py
```

**Inputs**:
- Directory: `genai_results_batches_40k/LLM_results/`
- CSV files: `genai_detection_results_Batch_*.csv`

**Outputs**:
- Combined CSV: `genai_results_batches_40k/combined_llm_results.csv`

**Output Format**:
- Columns: `batch`, `file_name`, ... (all issue columns), `prompt`
- All rows from all batch files combined
- Batch numbers extracted from filenames
- Prompt labels assigned based on batch number

---

### `evaluate_new_batches.py`

**Purpose**: Automatically evaluate new batches that don't have GT comparison reports yet.

**Key Features**:
- Finds batches with LLM results but no evaluation reports
- Runs `compare_results_with_gt.py` for each missing batch
- Updates `batch_results_summary.csv` with new evaluation results
- Handles batch discovery and report generation

**Usage**:
```bash
python scripts/evaluate_new_batches.py
```

**Inputs**:
- LLM results directory: `genai_results_batches_40k/LLM_results/`
- Evaluation reports directory: `genai_results_batches_40k/LLM_vs_GT/`
- Ground truth CSV: `*GT*.csv` (auto-detected in project root)

**Outputs**:
- Evaluation reports: `genai_results_batches_40k/LLM_vs_GT/{batch_name}_vs_GT_report.txt`
- Updated summary: `genai_results_batches_40k/batch_results_summary.csv`

---

## Analysis & Reporting Scripts

### `reporting.py`

**Purpose**: Output generation utilities for email QA system.

**Key Functions**:
- `print_console_summary()` - Print detection summary to console
- `save_results()` - Save DataFrame to CSV file
- `generate_genai_summary()` - Generate markdown summary report

**Usage**: Not run directly. Imported as a utility module by `email_qa_system.py`.

**Features**:
- Console output with issue statistics
- CSV file generation with all detection results
- Markdown summary with issue breakdowns and severity scores
- Weighted severity calculation

---

### `generate_batch_summary.py`

**Purpose**: Generate a summary CSV table from all batch comparison reports.

**Key Features**:
- Parses all evaluation report files (`*_vs_GT_report.txt`)
- Extracts metrics (accuracy, precision, recall) for each batch
- Creates summary table with one row per batch
- Includes per-issue accuracy columns

**Usage**:
```bash
python scripts/generate_batch_summary.py
```

**Inputs**:
- Evaluation reports: `genai_results_batches_40k/LLM_vs_GT/*_vs_GT_report.txt`

**Outputs**:
- Summary CSV: `genai_results_batches_40k/batch_results_summary.csv`

**Output Format**:
- One row per batch
- Columns: `batch`, `total_emails`, `emails_in_gt`, `overall_accuracy`, `precision_*`, `recall_*` (for each issue type)

---

### `analyze_email_differences.py`

**Purpose**: Analyze differences between good and problematic emails to understand why LLM fails.

**Key Features**:
- Extracts HTML content from .eml files
- Checks for content codes (header, hero, body, view_online, footer)
- Compares email structure between good and problematic examples
- Identifies structural differences that may cause LLM failures

**Usage**:
```bash
python scripts/analyze_email_differences.py
```

**Inputs**:
- Email files: `.eml` files in `problematic_emails/` directory (or specified paths)

**Outputs**:
- Console output with structural analysis
- Content code detection results
- Comparison between good and problematic emails

---

### `find_problematic_emails.py`

**Purpose**: Find the most problematic emails from low-performance batches that have the biggest mismatches with ground truth.

**Key Features**:
- Analyzes batch CSV files for mismatches with GT
- Identifies false positives (LLM says has issues, GT says no)
- Identifies false negatives (GT says has issues, LLM says no)
- Ranks emails by mismatch severity
- Exports problematic emails for further analysis

**Usage**:
```bash
python scripts/find_problematic_emails.py
```

**Inputs**:
- Batch CSV files: `genai_results_batches_40k/LLM_results/*.csv`
- Ground truth CSV: `50kGT_names.csv`

**Outputs**:
- Console output with mismatch analysis
- Lists of false positives and false negatives
- Mismatch severity rankings

---

## Configuration & Helper Scripts

### `config.py`

**Purpose**: Shared configuration constants for all scripts.

**Configuration Variables**:
- `BEDROCK_REGION` - AWS region for Bedrock (default: "us-east-1")
- `BEDROCK_MODEL_ID` - Claude model ID (default: "us.anthropic.claude-sonnet-4-20250514-v1:0")
- `BUCKET_NAME` - S3 bucket name (default: "email-qa-data")
- `PREFIX` - S3 prefix path (default: "emails_10k/test_set/")
- `DATA_DIR` - Local data directory path
- `RESULTS_DIR` - Local results directory path
- `VISUALIZATIONS_DIR` - Local visualizations directory path
- `OFFER_WEAK_KEYWORDS` - Keywords for weak offer detection
- `OFFER_STRONG_PATTERNS` - Regex patterns for strong offer detection

**Usage**: Not run directly. Imported by other scripts to access configuration.

---

### `prompt_utils.py`

**Purpose**: Prompt management utilities for loading and formatting prompt templates.

**Key Functions**:
- `load_prompt_template()` - Load prompt template from text file
- `create_detection_prompt()` - Build complete LLM prompt with email content

**Usage**: Not run directly. Imported as a utility module by `email_qa_system.py`.

**Features**:
- Handles relative and absolute paths
- Formats prompt template with email content, subject, and recipient
- No truncation: passes full email content to LLM

---

### `count_s3_emails.py`

**Purpose**: Quick script to count emails in S3 bucket and show file size statistics.

**Key Features**:
- Counts all .eml files in S3 bucket
- Calculates file size statistics (total, average, min, max)
- Shows breakdown by subfolder
- Provides quick verification of S3 access

**Usage**:
```bash
python scripts/count_s3_emails.py
```

**Inputs**:
- S3 bucket and prefix (from `config.py`)

**Outputs**:
- Console output with email count and size statistics

---

## Token Counting Scripts

### `count_prompt_tokens.py`

**Purpose**: Count tokens in the detection prompt to check if it's too long.

**Key Features**:
- Uses `tiktoken` library (cl100k_base encoding for Claude)
- Counts tokens in prompt template (without email content)
- Estimates total tokens for different email sizes
- Checks against model token limits (Claude 3.7: 1M, Claude 4.2: 200K)
- Provides recommendations for large prompts

**Usage**:
```bash
python scripts/count_prompt_tokens.py
```

**Inputs**:
- Prompt template: `detection_prompt_v5.txt`
- Sample email content (for testing)

**Outputs**:
- Console output with token counts and estimates
- Warnings if prompt exceeds model limits
- Recommendations for optimization

**Dependencies**:
- `tiktoken` - Token counting library (install with `pip install tiktoken`)

---

### `check_prompt_tokens_sagemaker.py`

**Purpose**: Quick token count check for SageMaker notebook environment.

**Key Features**:
- Simplified version of `count_prompt_tokens.py`
- Works without full project structure
- Falls back to rough estimate (chars/4) if `tiktoken` not available
- Provides quick token estimates for different email sizes

**Usage**:
```bash
# Run in SageMaker notebook
python scripts/check_prompt_tokens_sagemaker.py
```

**Inputs**:
- Prompt template: `detection_prompt_v5.txt` (in current directory)

**Outputs**:
- Console output with token analysis
- Estimates for different email sizes
- Model limit warnings

---

## Prompt Template

### `detection_prompt_v5.txt`

**Purpose**: LLM prompt template for email issue detection.

**Key Features**:
- Defines all 15 issue types with detailed detection criteria
- Provides examples and code samples for content code detection
- Includes JSON schema for structured output
- Escaped regex patterns to prevent Python `.format()` conflicts
- Instructions for parsing raw .eml file content

**Usage**: Loaded automatically by `email_qa_system.py` (default) or specified via `--prompt` argument.

**Format**:
- Uses Python `.format()` placeholders: `{subject}`, `{to_email}`, `{email_content}`
- Contains detailed instructions for each issue type
- Includes JSON output schema

---

## Script Dependencies

### Core Dependencies
- `boto3` - AWS SDK for Python (S3, Bedrock)
- `pandas` - Data manipulation and analysis
- `tqdm` - Progress bars
- `tiktoken` - Token counting (optional, for token analysis scripts)

### Internal Dependencies
```
email_qa_system.py
├── baseline_detection.py (parsing utilities, weights)
├── prompt_utils.py (prompt loading)
├── batch_utils.py (batch processing)
├── reporting.py (output generation)
└── config.py (configuration)

compare_results_with_gt.py
└── pandas (standalone)

combine_batch_results.py
└── pandas (standalone)

count_s3_emails_simple.py
├── boto3
└── pandas
```

---

## Common Workflows

### 1. Process All Emails from S3
```bash
python scripts/email_qa_system.py
```

### 2. Test Single Batch
```bash
python scripts/email_qa_system.py --single-batch Batch_31
```

### 3. Validate Against Ground Truth
```bash
python scripts/compare_results_with_gt.py genai_detection_results_Batch_31.csv 50kGT_names.csv
```

### 4. Combine All Batch Results
```bash
python scripts/combine_batch_results.py
```

### 5. Evaluate New Batches
```bash
python scripts/evaluate_new_batches.py
```

### 6. Generate Batch Summary
```bash
python scripts/generate_batch_summary.py
```

### 7. Verify S3 Emails Against GT
```bash
# Edit PREFIX and GT_CSV_FILE in script, then:
python scripts/count_s3_emails_simple.py
```

---

## Notes

- All scripts assume AWS credentials are configured (via `~/.aws/credentials` or environment variables)
- S3 bucket and prefix are configured in `config.py` (can be overridden)
- Prompt template is `detection_prompt_v5.txt` by default
- Progress tracking allows resuming interrupted runs
- Batch processing organizes emails by S3 folder structure (Batch_XX folders)
- All issue detection is LLM-only (no regex fallback in production)

