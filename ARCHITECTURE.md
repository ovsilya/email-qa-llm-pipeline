# System Architecture

This document describes the architecture of the Email Quality Assurance System, including component interactions, data flows, and script execution order.

## Table of Contents

1. [High-Level Architecture](#high-level-architecture)
2. [Component Overview](#component-overview)
3. [Data Flow](#data-flow)
4. [Script Execution Flows](#script-execution-flows)
5. [Workflow Diagrams](#workflow-diagrams)
6. [Component Interactions](#component-interactions)

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         Email Quality Assurance System                  │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    │                               │
            ┌───────▼───────┐              ┌────────▼────────┐
            │  Data Sources │              │  AWS Services   │
            └───────┬───────┘              └────────┬────────┘
                    │                               │
        ┌───────────┼───────────┐                   │
        │           │           │                   │
    ┌───▼───┐   ┌───▼───┐   ┌───▼───┐       ┌───────▼────────┐
    │  S3   │   │  GT   │   │ Local │       │  AWS Bedrock   │
    │Bucket │   │  CSV  │   │ Files │       │  (Claude 4)    │
    └───┬───┘   └───┬───┘   └───┬───┘       └───────┬────────┘
        │           │           │                   │
        └───────────┼───────────┘                   │
                    │                               │
        ┌───────────▼───────────────────────────────▼───────────┐
        │              Core Processing Layer                    │
        │  ┌─────────────────────────────────────────────────┐  │
        │  │  email_qa_system.py (Main Detection Engine)     │  │
        │  └─────────────────────────────────────────────────┘  │
        │  ┌─────────────────────────────────────────────────┐  │
        │  │  Supporting Modules:                            │  │
        │  │  - baseline_detection.py (Parsing Utilities)    │  │
        │  │  - prompt_utils.py (Prompt Management)          │  │
        │  │  - batch_utils.py (Batch Processing)            │  │
        │  │  - reporting.py (Output Generation)             │  │
        │  └─────────────────────────────────────────────────┘  │
        └───────────────────────────┬───────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    │                               │
        ┌───────────▼──────────┐        ┌───────────▼──────────┐
        │  Validation Layer    │        │  Analysis Layer      │
        │  - compare_results   │        │  - analyze_email_    │
        │    _with_gt.py       │        │    differences.py    │
        │  - count_s3_emails   │        │  - find_problematic  │
        │    _simple.py        │        │    _emails.py        │
        └──────────────────────┘        └──────────────────────┘
                    │                               │
        ┌───────────▼───────────────────────────────▼───────────┐
        │              Reporting & Aggregation Layer            │
        │  - combine_batch_results.py                           │
        │  - generate_batch_summary.py                          │
        │  - evaluate_new_batches.py                            │
        └───────────────────────────┬───────────────────────────┘
                                    │
                    ┌───────────────▼───────────────┐
                    │      Output Files             │
                    │  - CSV Results                │
                    │  - Markdown Reports           │
                    │  - Summary Tables             │
                    └───────────────────────────────┘
```

---

## Component Overview

### Core Components

#### 1. **Main Detection Engine** (`email_qa_system.py`)
- **Role**: Primary orchestrator for email processing
- **Responsibilities**:
  - S3 email retrieval
  - LLM-based issue detection
  - Batch processing coordination
  - Progress tracking
  - Result aggregation

#### 2. **Parsing Utilities** (`baseline_detection.py`)
- **Role**: Email parsing and S3 operations
- **Functions**:
  - `parse_eml_content()` - Parse raw .eml files
  - `extract_html_content()` - Extract HTML from emails
  - `fetch_file()` - Download from S3
  - `list_files()` - List S3 objects
  - `calculate_weighted_severity()` - Calculate severity scores

#### 3. **Prompt Management** (`prompt_utils.py`)
- **Role**: LLM prompt loading and formatting
- **Functions**:
  - `load_prompt_template()` - Load prompt from file
  - `create_detection_prompt()` - Format prompt with email content

#### 4. **Batch Processing** (`batch_utils.py`)
- **Role**: Batch organization and progress tracking
- **Functions**:
  - `organize_emails_by_batch()` - Group emails by S3 folders
  - `load_progress()` / `save_progress()` - Progress checkpointing
  - `verify_s3_access()` - Pre-flight S3 verification
  - `process_batch()` - Process single batch with tracking

#### 5. **Output Generation** (`reporting.py`)
- **Role**: Result formatting and reporting
- **Functions**:
  - `save_results()` - Save DataFrame to CSV
  - `print_console_summary()` - Console output
  - `generate_genai_summary()` - Markdown report generation

#### 6. **Configuration** (`config.py`)
- **Role**: Centralized configuration
- **Settings**:
  - AWS credentials and regions
  - S3 bucket and prefix paths
  - Model IDs and parameters
  - Directory paths

### Validation Components

#### 7. **GT Comparison** (`compare_results_with_gt.py`)
- **Role**: Compare LLM results with ground truth
- **Output**: Accuracy metrics and comparison reports

#### 8. **S3 Validation** (`count_s3_emails_simple.py`)
- **Role**: Validate S3 bucket contents against GT CSV
- **Output**: Updated GT CSV with `missing_in_s3` column

### Analysis Components

#### 9. **Email Analysis** (`analyze_email_differences.py`)
- **Role**: Analyze differences between good and problematic emails
- **Output**: Structural analysis reports

#### 10. **Problematic Email Finder** (`find_problematic_emails.py`)
- **Role**: Identify emails with largest GT mismatches
- **Output**: Lists of false positives/negatives

### Aggregation Components

#### 11. **Batch Combiner** (`combine_batch_results.py`)
- **Role**: Combine individual batch CSVs into single file
- **Output**: `combined_llm_results.csv`

#### 12. **Batch Summary Generator** (`generate_batch_summary.py`)
- **Role**: Generate summary table from evaluation reports
- **Output**: `batch_results_summary.csv`

#### 13. **Batch Evaluator** (`evaluate_new_batches.py`)
- **Role**: Automatically evaluate new batches
- **Output**: Evaluation reports and updated summary

---

## Data Flow

### Primary Detection Flow

```
┌─────────────┐
│  S3 Bucket  │
│ (.eml files)│
└──────┬──────┘
       │
       │ 1. List files
       ▼
┌─────────────────┐
│ list_files()    │
│ (baseline_      │
│  detection.py)  │
└──────┬──────────┘
       │
       │ 2. Email keys
       ▼
┌─────────────────┐
│ organize_emails │
│ _by_batch()     │
│ (batch_utils.py)│
└──────┬──────────┘
       │
       │ 3. Batch groups
       ▼
┌─────────────────┐
│ process_batch() │
│ (batch_utils.py)│
└──────┬──────────┘
       │
       │ 4. For each email
       ▼
┌─────────────────┐
│ fetch_file()    │
│ (baseline_      │
│  detection.py)  │
└──────┬──────────┘
       │
       │ 5. Raw .eml bytes
       ▼
┌─────────────────┐
│ parse_eml_      │
│ content()       │
│ (baseline_      │
│  detection.py)  │
└──────┬──────────┘
       │
       │ 6. Headers + HTML
       ▼
┌─────────────────┐
│ create_         │
│ detection_      │
│ prompt()        │
│(prompt_utils.py)│
└──────┬──────────┘
       │
       │ 7. Formatted prompt
       ▼
┌─────────────────┐
│ detect_issues_  │
│ with_genai()    │
│ (email_qa_      │
│  system.py)     │
└──────┬──────────┘
       │
       │ 8. API call
       ▼
┌─────────────────┐
│ AWS Bedrock     │
│ (Claude 4)      │
└──────┬──────────┘
       │
       │ 9. JSON response
       ▼
┌─────────────────┐
│ Parse JSON      │
│ Validate issues │
│ Calculate       │
│ severity        │
└──────┬──────────┘
       │
       │ 10. Detection results
       ▼
┌─────────────────┐
│ save_results()  │
│ (reporting.py)  │
└──────┬──────────┘
       │
       │ 11. CSV file
       ▼
┌─────────────┐
│ Results CSV │
└─────────────┘
```

### Validation Flow

```
┌──────────────────┐         ┌──────────────┐
│ LLM Results CSV  │         │ Ground Truth │
│ (per batch)      │         │ CSV          │
└────────┬─────────┘         └──────┬───────┘
         │                          │
         │ 1. Load CSVs             │
         ▼                          ▼
┌─────────────────────────────────────────┐
│ compare_results_with_gt.py              │
│  - Merge by email filename              │
│  - Compare issue flags                  │
│  - Calculate accuracy metrics           │
└───────────────┬─────────────────────────┘
                │
                │ 2. Metrics
                ▼
┌───────────────────────────────┐
│ Evaluation Report             │
│ - Overall accuracy            │
│ - Per-issue precision/recall  │
│ - False positives/negatives   │
└───────────────────────────────┘
```

### Aggregation Flow

```
┌─────────────────────────────┐
│ Individual Batch CSVs       │
│ genai_detection_results_    │
│ Batch_*.csv                 │
└──────────────┬──────────────┘
               │
               │ 1. Read all CSVs
               ▼
┌──────────────────────────────┐
│ combine_batch_results.py     │
│  - Add 'batch' column        │
│  - Add 'prompt' column       │
│  - Concatenate all rows      │
└──────────────┬───────────────┘
               │
               │ 2. Combined CSV
               ▼
┌──────────────────────────────┐
│ combined_llm_results.csv     │
└──────────────────────────────┘
```

---

## Script Execution Flows

### Flow 1: Full Batch Processing (40k Dataset)

**Purpose**: Process all emails from S3 in batches with progress tracking

**Execution Order**:

```
1. email_qa_system.py --batch-mode --verify
   │
   ├─> verify_s3_access() [batch_utils.py]
   │   └─> Check S3 access, list all emails, organize by batch
   │
   └─> Exit (verification only)

2. email_qa_system.py --batch-mode --resume
   │
   ├─> run_genai_detection() [email_qa_system.py]
   │   │
   │   ├─> list_files() [baseline_detection.py]
   │   │   └─> Get all .eml keys from S3
   │   │
   │   ├─> organize_emails_by_batch() [batch_utils.py]
   │   │   └─> Group emails by Batch_XX folders
   │   │
   │   ├─> load_progress() [batch_utils.py]
   │   │   └─> Load progress.json (skip completed batches/emails)
   │   │
   │   └─> For each batch:
   │       │
   │       └─> process_batch() [batch_utils.py]
   │           │
   │           └─> For each email (parallel):
   │               │
   │               └─> process_single_email() [email_qa_system.py]
   │                   │
   │                   ├─> fetch_file() [baseline_detection.py]
   │                   │   └─> Download .eml from S3
   │                   │
   │                   ├─> parse_eml_content() [baseline_detection.py]
   │                   │   └─> Extract headers
   │                   │
   │                   ├─> create_detection_prompt() [prompt_utils.py]
   │                   │   ├─> load_prompt_template()
   │                   │   └─> Format with email content
   │                   │
   │                   ├─> detect_issues_with_genai() [email_qa_system.py]
   │                   │   └─> Call AWS Bedrock API
   │                   │
   │                   └─> Return detection result
   │
   └─> save_results() [reporting.py] (per batch)
       └─> Save genai_detection_results_Batch_XX.csv

3. compare_results_with_gt.py --batch [genai_results_batches_40k/LLM_results] [50kGT_names.csv] [reports_results]
   │
   └─> For each batch CSV:
       │
       └─> compare_results() [compare_results_with_gt.py]
           │
           ├─> Load LLM results CSV
           ├─> Load GT CSV
           ├─> Merge by email filename
           ├─> Calculate accuracy metrics
           └─> Save evaluation report

4. generate_batch_summary.py
   │
   └─> parse_report_file() [for each evaluation report]
       │
       └─> Extract metrics → batch_results_summary.csv
```

**Output Files**:
- `genai_results_batches_40k/LLM_results/genai_detection_results_Batch_*.csv` (per batch)
- `genai_results_batches_40k/LLM_vs_GT/*_vs_GT_report.txt` (per batch)
- `genai_results_batches_40k/batch_results_summary.csv` (summary table)
- `reports_results/progress.json` (progress tracking)

---

### Flow 2: Single Batch Testing

**Purpose**: Test detection on a single batch for debugging/validation

**Execution Order**:

```
1. email_qa_system.py --batch-mode --single-batch Batch_31
   │
   └─> run_genai_detection() [email_qa_system.py]
       │
       ├─> Filter emails for Batch_31 only
       │
       └─> Process Batch_31 (same as Flow 1, but single batch)
           │
           └─> Save to: reports_results/Batch_31/genai_detection_results_Batch_31.csv

2. compare_results_with_gt.py genai_detection_results_Batch_31.csv 50kGT_names.csv
   │
   └─> Generate evaluation report for Batch_31
```

**Output Files**:
- `reports_results/Batch_31/genai_detection_results_Batch_31.csv`
- `{batch_name}_vs_GT_report.txt`

---

### Flow 3: S3 Validation

**Purpose**: Verify which emails from GT CSV exist in S3 bucket

**Execution Order**:

```
1. count_s3_emails_simple.py
   │
   ├─> get_s3_email_set() [count_s3_emails_simple.py]
   │   └─> Scan S3 bucket, collect all .eml filenames
   │
   ├─> load_gt_emails() [count_s3_emails_simple.py]
   │   └─> Load GT CSV, extract email column
   │
   └─> verify_emails() [count_s3_emails_simple.py]
       │
       ├─> Compare S3 emails vs GT emails
       ├─> Add 'missing_in_s3' column to GT CSV
       └─> Save updated GT CSV
```

**Output Files**:
- Updated GT CSV with `missing_in_s3` column (TRUE/FALSE)

---

### Flow 4: Combine and Analyze Results

**Purpose**: Aggregate all batch results and generate summary

**Execution Order**:

```
1. combine_batch_results.py
   │
   ├─> Read all genai_detection_results_Batch_*.csv files
   ├─> Add 'batch' column (extracted from filename)
   ├─> Add 'prompt' column (based on batch number)
   └─> Save combined_llm_results.csv

2. evaluate_new_batches.py (optional - for new batches)
   │
   ├─> find_missing_batches() [evaluate_new_batches.py]
   │   └─> Find batches with LLM results but no evaluation reports
   │
   └─> For each missing batch:
       │
       └─> Run compare_results_with_gt.py (subprocess)
           └─> Generate evaluation report

3. generate_batch_summary.py
   │
   ├─> Parse all evaluation reports (*_vs_GT_report.txt)
   ├─> Extract metrics (accuracy, precision, recall)
   └─> Save batch_results_summary.csv
```

**Output Files**:
- `genai_results_batches_40k/combined_llm_results.csv`
- `genai_results_batches_40k/batch_results_summary.csv`

---

### Flow 5: Problematic Email Analysis

**Purpose**: Identify emails with largest mismatches for debugging

**Execution Order**:

```
1. find_problematic_emails.py
   │
   ├─> Load batch CSV files
   ├─> Load GT CSV
   ├─> analyze_batch_mismatches() [find_problematic_emails.py]
   │   │
   │   ├─> Merge batch results with GT
   │   ├─> Identify false positives (LLM says issue, GT says no)
   │   ├─> Identify false negatives (GT says issue, LLM says no)
   │   └─> Rank by mismatch severity
   │
   └─> Export problematic emails list

2. analyze_email_differences.py (optional - for specific emails)
   │
   ├─> Extract HTML from .eml files
   ├─> check_content_codes() [analyze_email_differences.py]
   │   └─> Check for content codes (header, hero, body, etc.)
   │
   └─> Compare structure between good and problematic emails
```

**Output Files**:
- Console output with problematic email lists
- Structural analysis reports

---

## Workflow Diagrams

### Complete End-to-End Workflow

```
┌─────────────────────────────────────────────────────────────────────┐
│                        COMPLETE WORKFLOW                             │
└─────────────────────────────────────────────────────────────────────┘

Phase 1: Data Preparation
──────────────────────────
┌─────────────┐
│ S3 Bucket   │──┐
│ (Raw .eml)  │  │
└─────────────┘  │
                 │
┌─────────────┐  │
│ GT CSV      │──┼──> count_s3_emails_simple.py
│ (Ground     │  │    └─> Validate S3 vs GT
│  Truth)     │  │    └─> Add missing_in_s3 column
└─────────────┘  │
                 │
                 ▼
         ┌───────────────┐
         │ Verified Data │
         └───────┬───────┘

Phase 2: Detection
──────────────────
                 │
                 ▼
         ┌───────────────────────┐
         │ email_qa_system.py    │
         │ --batch-mode          │
         │ --resume              │
         └───────┬───────────────┘
                 │
                 ├─> Verify S3 access
                 ├─> Organize by batches
                 ├─> Load progress (resume)
                 │
                 └─> For each batch:
                     │
                     ├─> Process emails (parallel)
                     │   │
                     │   ├─> Fetch from S3
                     │   ├─> Parse .eml
                     │   ├─> Format prompt
                     │   ├─> Call AWS Bedrock
                     │   └─> Parse JSON response
                     │
                     └─> Save batch CSV
                         
                         ▼
                 ┌───────────────┐
                 │ Batch CSVs    │
                 │ (per batch)   │
                 └───────┬───────┘

Phase 3: Validation
───────────────────
                 │
                 ▼
         ┌──────────────────────────┐
         │ compare_results_with_gt  │
         │ .py --batch              │
         └───────┬──────────────────┘
                 │
                 ├─> For each batch CSV:
                 │   │
                 │   ├─> Load LLM results
                 │   ├─> Load GT CSV
                 │   ├─> Merge by filename
                 │   ├─> Calculate metrics
                 │   └─> Save evaluation report
                 │
                 └─> Evaluation reports
                     
                     ▼
             ┌───────────────┐
             │ Eval Reports  │
             │ (per batch)   │
             └───────┬───────┘

Phase 4: Aggregation
────────────────────
                 │
                 ▼
         ┌───────────────────────┐
         │ combine_batch_        │
         │ results.py            │
         └───────┬───────────────┘
                 │
                 └─> Combine all batch CSVs
                     └─> Add batch & prompt columns
                         
                         ▼
                 ┌───────────────┐
                 │ Combined CSV  │
                 └───────┬───────┘
                         │
                         ▼
                 ┌───────────────────────┐
                 │ generate_batch_       │
                 │ summary.py            │
                 └───────┬───────────────┘
                         │
                         └─> Parse evaluation reports
                             └─> Extract metrics
                                 
                                 ▼
                         ┌───────────────┐
                         │ Summary Table │
                         │ (all batches) │
                         └───────────────┘
```

### Single Email Processing Flow

```
┌─────────────────────────────────────────────────────────────┐
│           SINGLE EMAIL PROCESSING DETAIL                    │
└─────────────────────────────────────────────────────────────┘

Email File: Email_12345.eml
────────────────────────────

1. S3 Retrieval
   ┌────────────────┐
   │ S3: s3://      │
   │ email-qa-data/ │
   │ emails_50k/    │
   │ Batch_31/      │
   │ Email_12345    │
   │ .eml           │
   └──────┬─────────┘
          │
          │ fetch_file()
          ▼
   ┌──────────────┐
   │ Raw .eml     │
   │ bytes        │
   └──────┬───────┘

2. Parsing
          │
          │ parse_eml_content()
          ▼
   ┌───────────────────────┐
   │ Headers:              │
   │ - Subject             │
   │ - From                │
   │ - To                  │
   │ - Date                │
   │                       │
   │ HTML Content:         │
   │ - Full HTML body      │
   │ - Links               │
   │ - Images              │
   └──────┬────────────────┘

3. Prompt Creation
          │
          │ create_detection_prompt()
          │   ├─> load_prompt_template()
          │   │   └─> Read detection_prompt_v5.txt
          │   │
          │   └─> Format template:
          │       - {subject} → "Welcome to ExampleCo"
          │       - {to_email} → "user@example.com"
          │       - {email_content} → Full .eml content
          ▼
   ┌───────────────────────┐
   │ Formatted Prompt      │
   │ (Template + Email)    │
   │ ~15-50K tokens        │
   └──────┬────────────────┘

4. LLM Detection
          │
          │ detect_issues_with_genai()
          │   └─> AWS Bedrock API call
          │       - Model: Claude 4 Sonnet
          │       - Max tokens: 4096
          │       - Thinking budget: 1024
          ▼
   ┌───────────────────────┐
   │ JSON Response:        │
   │ {                     │
   │   "no_subject": false,│
   │   "no_from": false,   │
   │   "no_header": false, │
   │   "no_hero": false,   │
   │   ... (15 issues)     │
   │ }                     │
   └──────┬────────────────┘

5. Result Processing
          │
          │ Validate JSON
          │ Calculate severity
          │ Add metadata
          ▼
   ┌───────────────────────┐
   │ Detection Result:     │
   │ - file_name           │
   │ - 15 issue flags      │
   │ - num_issues          │
   │ - weighted_severity   │
   │ - genai_success       │
   └──────┬────────────────┘
          │
          │ Append to batch results
          ▼
   ┌──────────────────────┐
   │ Batch CSV Row        │
   └──────────────────────┘
```

---

## Component Interactions

### Module Dependency Graph

```
email_qa_system.py
├── baseline_detection.py
│   ├── config.py
│   └── boto3 (S3 client)
│
├── prompt_utils.py
│   └── Path (file operations)
│
├── batch_utils.py
│   ├── baseline_detection.py
│   │   └── (fetch_file, list_files)
│   └── reporting.py
│       └── (save_results)
│
├── reporting.py
│   └── baseline_detection.py
│       └── (ISSUE_WEIGHTS, calculate_weighted_severity)
│
└── config.py

compare_results_with_gt.py
└── pandas (standalone)

combine_batch_results.py
└── pandas (standalone)

count_s3_emails_simple.py
├── boto3 (S3 client)
└── pandas

generate_batch_summary.py
└── pandas (standalone)

evaluate_new_batches.py
└── subprocess (calls compare_results_with_gt.py)
```

### Data Exchange Between Components

```
┌─────────────────────────────────────────────────────────────┐
│              DATA EXCHANGE PATTERNS                         │
└─────────────────────────────────────────────────────────────┘

1. S3 → Detection
   ┌─────────┐      fetch_file()      ┌───────────────┐
   │ S3      │ ─────────────────────> │ baseline_     │
   │ Bucket  │                        │ detection.py  │
   └─────────┘                        └───────┬───────┘
                                              │
                                              │ .eml bytes
                                              ▼
                                        ┌──────────────┐
                                        │ email_qa_    │
                                        │ system.py    │
                                        └──────────────┘

2. Detection → LLM
   ┌──────────────┐    create_detection_   ┌──────────────┐
   │ email_qa_    │    prompt()            │ prompt_utils │
   │ system.py    │ ─────────────────────> │ .py          │
   └───────┬──────┘                        └──────┬───────┘
           │                                      │
           │ Raw .eml                             │ Formatted
           │ content                              │ prompt
           │                                      │
           ▼                                      ▼
   ┌──────────────────────────────────────────────────┐
   │ detect_issues_with_genai()                       │
   │ └─> AWS Bedrock API call                         │
   └──────────────────────────────────────────────────┘

3. Detection → Results
   ┌──────────────┐    Detection      ┌──────────────┐
   │ email_qa_    │    results        │ reporting.py │
   │ system.py    │ ────────────────> │              │
   └──────────────┘    (dict)         └──────┬───────┘
                                             │
                                             │ save_results()
                                             ▼
                                          ┌──────────────┐
                                          │ CSV File     │
                                          └──────────────┘

4. Results → Validation
   ┌──────────────┐    CSV files       ┌────────────────────┐
   │ Batch CSVs   │ ─────────────────> │ compare_results_   │
   │              │                    │ with_gt.py         │
   └──────────────┘                    └───────┬────────────┘
                                               │
   ┌──────────────┐    GT CSV                  │
   │ GT CSV       │ ───────────────────────────┘
   └──────────────┘                            │
                                               │ Metrics
                                               ▼
                                          ┌──────────────┐
                                          │ Eval Report  │
                                          └──────────────┘

5. Aggregation
   ┌──────────────┐    Batch CSVs      ┌──────────────────┐
   │ Batch CSVs   │ ─────────────────> │ combine_batch_   │
   │ (multiple)   │                    │ results.py       │
   └──────────────┘                    └───────┬──────────┘
                                               │
                                               │ Combined
                                               ▼
                                          ┌──────────────┐
                                          │ Combined     │
                                          │ CSV          │
                                          └──────────────┘
```

---

## Execution Modes

### Mode 1: Verification Only
```bash
python scripts/email_qa_system.py --batch-mode --verify
```
- **Purpose**: Pre-flight check before long runs
- **Actions**: Verify S3 access, list batches, check structure
- **Output**: Console report only, no processing

### Mode 2: Full Batch Processing
```bash
python scripts/email_qa_system.py --batch-mode --resume
```
- **Purpose**: Process all emails in batches
- **Actions**: Process all batches, save per-batch CSVs, track progress
- **Output**: Multiple batch CSV files, progress.json

### Mode 3: Single Batch Testing
```bash
python scripts/email_qa_system.py --batch-mode --single-batch Batch_31
```
- **Purpose**: Test/debug single batch
- **Actions**: Process only specified batch
- **Output**: Single batch CSV in named folder

### Mode 4: Non-Batch Processing
```bash
python scripts/email_qa_system.py --limit 100
```
- **Purpose**: Process small subset without batch organization
- **Actions**: Process emails sequentially, single CSV output
- **Output**: Single CSV file, markdown summary

---

## Key Design Decisions

### 1. **Batch Processing Architecture**
- **Decision**: Organize emails by S3 folder structure (Batch_XX)
- **Rationale**: 
  - Natural organization from data source
  - Enables parallel processing
  - Allows resume capability
  - Facilitates incremental validation

### 2. **Progress Tracking**
- **Decision**: JSON-based progress file with batch and email tracking
- **Rationale**:
  - Enables resume after interruptions
  - Granular tracking (batch + individual email level)
  - Lightweight and human-readable

### 3. **LLM-Only Detection**
- **Decision**: All 15 issues detected by LLM, no regex fallback
- **Rationale**:
  - Consistency across all issue types
  - Flexibility for new HTML structures
  - Eliminates regex pattern maintenance
  - Better accuracy on complex emails

### 4. **Modular Design**
- **Decision**: Separate modules for parsing, prompting, batching, reporting
- **Rationale**:
  - Reusability across scripts
  - Easier testing and maintenance
  - Clear separation of concerns

### 5. **Parallel Processing**
- **Decision**: ThreadPoolExecutor for parallel email processing
- **Rationale**:
  - Faster processing for large datasets
  - Configurable worker count
  - Handles rate limits gracefully

---

## Error Handling and Resilience

### Retry Logic
- **JSON Parsing**: Up to 3 retries with exponential backoff
- **API Rate Limits**: Automatic retry with backoff
- **S3 Errors**: Retry with exponential backoff

### Progress Recovery
- **Checkpointing**: Save progress after each batch
- **Resume Capability**: Skip completed batches/emails on restart
- **Partial Results**: Save batch CSV even if some emails fail

### Validation
- **Pre-flight Checks**: `--verify` mode before long runs
- **JSON Schema Validation**: Validate LLM response structure
- **Required Keys Check**: Ensure all 15 issues present in response

---

## Performance Considerations

### Parallelization
- **Email Level**: Parallel processing within batch (configurable workers)
- **Batch Level**: Sequential batch processing (prevents S3 rate limits)

### Token Management
- **No Truncation**: Full email content passed to LLM
- **Token Limits**: 4096 max tokens for response
- **Thinking Budget**: 1024 tokens for reasoning

### S3 Optimization
- **Batch Organization**: Group emails by folder to minimize S3 calls
- **Progress Tracking**: Skip already-processed emails
- **Verification**: Pre-flight check to avoid mid-run failures

---

## Summary

The Email Quality Assurance System follows a modular, batch-oriented architecture designed for processing large email datasets (10k-40k emails) with:

1. **Scalability**: Batch processing with resume capability
2. **Reliability**: Progress tracking and error recovery
3. **Flexibility**: Multiple execution modes (full, single batch, verification)
4. **Maintainability**: Modular design with clear separation of concerns
5. **Accuracy**: LLM-only detection for consistent, flexible issue identification

The system processes emails through a clear pipeline: S3 retrieval → parsing → LLM detection → validation → aggregation, with supporting scripts for analysis and reporting.

