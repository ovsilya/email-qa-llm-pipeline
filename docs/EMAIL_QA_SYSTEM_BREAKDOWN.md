# Email QA System Breakdown: `email_qa_system.py`

Complete guide to understanding how the GenAI email detection system works.

## Table of Contents
1. [Overview](#overview)
2. [Inputs](#inputs)
3. [Outputs](#outputs)
4. [Workflow](#workflow)
5. [Key Components](#key-components)
6. [Data Flow](#data-flow)
7. [Issue Detection Logic](#issue-detection-logic)
8. [Advanced Features](#advanced-features)

---

## Overview

**Purpose**: Uses AWS Bedrock (Claude 4 Sonnet) to analyze email HTML content and detect 9 specific quality issues automatically.

**Key Difference from Baseline**: Instead of regex-based rule detection, this uses AI to understand context and detect issues more intelligently.

**Architecture**: 
- Fetches emails from S3
- Processes in parallel (configurable workers)
- Uses Claude AI to analyze each email
- Combines AI results with rule-based heuristics
- Outputs CSV and summary reports

---

## Inputs

### Command Line Arguments

```bash
python scripts/email_qa_system.py [OPTIONS]
```

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--limit` | int | None | Max number of emails to process (None = all) |
| `--bucket` | str | `email-qa-data` | S3 bucket name |
| `--prefix` | str | `emails_10k/test_set/` | S3 prefix path |
| `--output` | str | `results/genai_detection_results.csv` | Output CSV file path |
| `--workers` | int | 3 | Number of parallel workers (1-10 recommended) |

### Example Usage

```bash
# Process 10 emails with default settings
python scripts/email_qa_system.py --limit 10

# Process 100 emails with 5 parallel workers
python scripts/email_qa_system.py --limit 100 --workers 5

# Process all emails from a different S3 location
python scripts/email_qa_system.py --bucket my-bucket --prefix emails/2024/
```

### Configuration (from `config.py`)

- **BEDROCK_MODEL_ID**: `us.anthropic.claude-sonnet-4-20250514-v1:0`
- **BEDROCK_REGION**: `us-east-1`
- **BUCKET_NAME**: `email-qa-data`
- **PREFIX**: `emails_10k/test_set/`

### Data Sources

1. **S3 Bucket**: Contains `.eml` email files
2. **Email Files**: Standard email format with headers and HTML body
3. **Baseline Detection**: Imports issue weights and helper functions

---

## Outputs

### 1. CSV Results File

**Location**: `results/genai_detection_results.csv`

**Columns**:

| Column | Type | Description |
|--------|------|-------------|
| `file_name` | string | Email filename |
| `no_subject` | boolean | Missing subject line |
| `no_header` | boolean | Missing header block |
| `no_hero` | boolean | Missing hero block |
| `no_body` | boolean | Missing body block |
| `no_view_online` | boolean | Missing "view online" link |
| `no_footer` | boolean | Missing footer block |
| `no_first_name` | boolean | Missing personalization |
| `no_offer` | boolean | Missing offer details |
| `no_phone_number` | boolean | Missing phone number |
| `no_unsub_link` | boolean | Missing unsubscribe link |
| `has_broken_links` | boolean | Contains broken links |
| `no_utm` | boolean | No UTM parameters in any link |
| `no_required_utm` | boolean | Missing required UTM trio |
| `has_base64_redirect` | boolean | Contains base64 redirects |
| `num_issues` | integer | Total count of issues found |
| `weighted_severity` | integer | Weighted severity score (0-15+) |

**Example Row**:
```csv
file_name,no_subject,no_first_name,no_offer,...,num_issues,weighted_severity
Email_001.eml,False,True,False,...,3,5
```

### 2. Summary Markdown Report

**Location**: `results/genai_detection_summary.md`

**Contents**:
- Total emails analyzed
- Issue breakdown by category
- Most problematic emails
- Severity distribution
- Quality assessment

### 3. Console Output

Real-time progress and statistics:
- Processing progress bar
- Success/failure counts
- Issue breakdown
- Block completeness stats
- Quality assessment

---

## Workflow

### High-Level Flow

```
1. Initialize AWS Clients (S3, Bedrock)
   ↓
2. List Email Files from S3
   ↓
3. Process Emails in Parallel
   ├─→ For each email:
   │   ├─→ Fetch from S3
   │   ├─→ Parse email headers & HTML
   │   ├─→ Extract & decode links
   │   ├─→ Build AI prompt
   │   ├─→ Call Claude API
   │   ├─→ Parse AI response
   │   ├─→ Apply post-processing heuristics
   │   ├─→ Detect email blocks
   │   └─→ Calculate severity scores
   ↓
4. Aggregate Results
   ↓
5. Generate Statistics
   ↓
6. Save CSV & Summary
```

### Detailed Step-by-Step

#### Step 1: Initialization
```python
# Lines 84-102
- Initialize S3 client (for fetching emails)
- Initialize Bedrock Runtime client (for AI calls)
- Handle authentication errors gracefully
```

#### Step 2: Discovery
```python
# Lines 672-678
- List all .eml files in S3 bucket/prefix
- Apply limit if specified
- Return list of S3 keys
```

#### Step 3: Parallel Processing
```python
# Lines 688-720
- Create ThreadPoolExecutor with N workers
- Submit all emails for processing
- Track progress with tqdm
- Collect results as they complete
```

#### Step 4: Single Email Processing
```python
# Function: process_single_email() (Lines 586-647)

1. Fetch email from S3
   ↓
2. Parse email headers (from, to, subject, date)
   ↓
3. Extract HTML content
   ↓
4. Call detect_issues_with_genai()
   ↓
5. Detect email blocks (header, hero, body, etc.)
   ↓
6. Calculate metrics (num_issues, weighted_severity)
   ↓
7. Return result dictionary
```

#### Step 5: AI Detection
```python
# Function: detect_issues_with_genai() (Lines 203-478)

1. Parse HTML with BeautifulSoup
   ↓
2. Extract all links
   ↓
3. Decode base64 redirect URLs
   ↓
4. Build comprehensive prompt
   ↓
5. Run text-based heuristics (phone, offer, unsubscribe)
   ↓
6. Call Claude API with retry logic
   ↓
7. Parse JSON response
   ↓
8. Apply post-processing overrides
   ↓
9. Optionally use vision fallback
   ↓
10. Return issues dictionary
```

#### Step 6: Results Aggregation
```python
# Lines 722-785
- Convert results to pandas DataFrame
- Calculate statistics
- Print summary to console
- Return DataFrame
```

#### Step 7: Output Generation
```python
# Lines 1094-1099
- Save CSV file
- Generate markdown summary
- Print completion message
```

---

## Key Components

### 1. Prompt Builder (`create_detection_prompt`)

**Purpose**: Creates the AI prompt sent to Claude

**Inputs**:
- `html_content`: Full HTML of email
- `subject`: Email subject line
- `to_email`: Recipient email
- `decoded_links`: List of decoded redirect URLs

**Process**:
- Truncates HTML if > 17,000 chars (keeps head + tail)
- Includes email metadata
- Lists all 9 issue definitions
- Provides detailed detection rules
- Specifies JSON output format

**Output**: Formatted prompt string

**Key Features**:
- Handles large HTML by keeping important parts (header + footer)
- Includes decoded redirect URLs for better UTM detection
- Clear instructions for each issue type

### 2. AI Detection Engine (`detect_issues_with_genai`)

**Purpose**: Main AI-powered issue detection

**Process Flow**:

```
1. Parse HTML
   ↓
2. Extract Links & Decode Redirects
   ↓
3. Build Prompt
   ↓
4. Run Text Heuristics (phone, offer, unsubscribe)
   ↓
5. Call Claude API (with retries)
   ↓
6. Parse JSON Response
   ↓
7. Validate All Keys Present
   ↓
8. Apply Post-Processing Overrides
   ↓
9. Optional Vision Fallback
   ↓
10. Return Results
```

**Retry Logic**:
- 3 attempts maximum
- Exponential backoff for rate limits (2^attempt seconds)
- Handles missing keys gracefully
- Validates JSON structure

**Post-Processing**:
- Overrides AI results with hard evidence (regex matches)
- Phone: If regex finds phone → override `no_phone_number = False`
- Unsubscribe: If found in text/links → override `no_unsub_link = False`
- Offer: If strong cues found → override `no_offer = False`
- UTM: Validates presence and required trio

### 3. Vision Fallback System

**Purpose**: Uses image analysis when text analysis might miss information

**When Activated**:
- Images present in email
- AND (weak text content OR missing core elements)

**Process**:
1. Collect up to 3 images (prioritizes hero/CTA/banner)
2. Fetch images from allowlisted domains only
3. Convert to base64
4. Send to Claude with images
5. Merge results (conservative OR logic)

**Security**:
- Only fetches from allowlisted domains
- Max 2MB per image
- Only PNG/JPEG/WebP formats
- Timeout: 3 seconds

### 4. Email Block Detection

**Purpose**: Detects structural email blocks using content codes

**Blocks Detected**:
- **Subject**: Email subject line
- **Header**: `COV.WEL.T00.F1.*` pattern
- **Hero**: `COV.WEL.T##.G1.*` pattern
- **Body**: `COV.WEL.T##.(H1|I1|J1|K1).*` pattern
- **View Online**: `COV.WEL.T##.A1.*` pattern
- **Footer**: `COV.WEL.T00.(W1|X1|Y1).*` pattern

**Implementation**: Uses regex patterns from `baseline_detection.py`

### 5. Severity Calculation

**Purpose**: Calculates weighted severity score

**Formula**:
```python
weighted_severity = sum(issue_weight for each issue found)
```

**Issue Weights**:
- **Weight 3 (Critical)**: `no_unsub_link`, `has_broken_links`
- **Weight 2 (High)**: `no_subject`, `no_header`, `no_footer`, `no_phone_number`, `no_required_utm`
- **Weight 1 (Medium)**: `no_first_name`, `no_hero`, `no_body`, `no_view_online`, `no_offer`, `no_utm`

**Example**:
- Email with `no_unsub_link` (3) + `no_phone_number` (2) + `no_offer` (1) = **Severity 6**

### 6. Parallel Processing

**Purpose**: Process multiple emails simultaneously

**Implementation**:
- Uses `ThreadPoolExecutor`
- Default: 3 workers
- Configurable via `--workers` argument

**Performance**:
- Sequential (1 worker): ~8-17 hours for 10K emails
- Default (3 workers): ~3-6 hours for 10K emails
- Fast (5 workers): ~2-4 hours (may hit rate limits)

**Rate Limiting**:
- Built-in exponential backoff
- Tracks rate limit errors
- Suggests reducing workers if needed

---

## Data Flow

### Input Data Structure

**S3 Email File (.eml format)**:
```
From: sender@example.com
To: recipient@example.com
Subject: Welcome to ExampleCo
Date: Mon, 1 Jan 2024 12:00:00 -0500
Content-Type: multipart/alternative

--boundary
Content-Type: text/html

<html>
  <body>
    <h1>Welcome!</h1>
    <a href="https://example.com?utm_source=email">Click here</a>
  </body>
</html>
```

### Processing Pipeline

```
S3 .eml File
    ↓
parse_eml_content() → Headers dict
    ↓
extract_html_content() → HTML string
    ↓
detect_issues_with_genai()
    ├─→ Parse HTML → BeautifulSoup object
    ├─→ Extract links → List of URLs
    ├─→ Decode redirects → Decoded URLs
    ├─→ Build prompt → String
    ├─→ Call Claude → JSON response
    └─→ Parse & validate → Issues dict
    ↓
detect_email_blocks() → Block flags dict
    ↓
calculate_weighted_severity() → Integer score
    ↓
Result Dictionary
    ↓
Aggregate → DataFrame
    ↓
Save CSV + Generate Summary
```

### Output Data Structure

**Result Dictionary** (per email):
```python
{
    "file_name": "Email_001.eml",
    "from": "sender@example.com",
    "to": "recipient@example.com",
    "subject": "Welcome to ExampleCo",
    "date": "Mon, 1 Jan 2024 12:00:00 -0500",
    "html_size_chars": 5432,
    "genai_success": True,
    "genai_error": None,
    "raw_response": "{...}",
    "no_subject": False,
    "no_first_name": True,
    "no_offer": False,
    "no_phone_number": True,
    "no_unsub_link": False,
    "has_broken_links": False,
    "no_utm": False,
    "no_required_utm": True,
    "has_base64_redirect": False,
    "no_header": False,
    "no_hero": False,
    "no_body": False,
    "no_view_online": False,
    "no_footer": False,
    "num_issues": 3,
    "weighted_severity": 4
}
```

---

## Issue Detection Logic

### The 9 Issues Detected

#### 1. `no_subject`
- **Detection**: Empty or whitespace-only subject
- **Weight**: 2 (High)
- **AI Logic**: Checks if subject exists and is non-empty

#### 2. `no_first_name`
- **Detection**: No personalization (first name) in subject or content
- **Weight**: 1 (Medium)
- **AI Logic**: Looks for name patterns in subject, to field, or body text

#### 3. `no_offer`
- **Detection**: No promotional content (discounts, deals, offers)
- **Weight**: 1 (Medium)
- **Heuristics**: Checks for keywords ("discount", "promo code", "free trial")
- **Strong Patterns**: Prices ($9.99), percentages (25%), "free X months"
- **AI Logic**: Distinguishes generic brand copy from actual offers

#### 4. `no_phone_number`
- **Detection**: No phone number in email
- **Weight**: 2 (High)
- **Formats Accepted**: (888) 555-0123, 888-555-0123, 888.555.0123, tel: links
- **Heuristics**: Regex pattern + tel: link detection
- **AI Logic**: Checks text, alt text, link text, and images

#### 5. `no_unsub_link`
- **Detection**: No unsubscribe link or text
- **Weight**: 3 (Critical)
- **Heuristics**: Case-insensitive "unsubscribe" search
- **AI Logic**: Checks text, links, alt text, images, decoded URLs

#### 6. `has_broken_links`
- **Detection**: Empty, invalid, or broken links
- **Weight**: 3 (Critical)
- **Broken Patterns**: Empty href, "#", "javascript:void(0)"
- **AI Logic**: Identifies broken links (not tracking redirects)

#### 7. `no_utm`
- **Detection**: No UTM parameters in any link
- **Weight**: 1 (Medium)
- **AI Logic**: Checks all links (raw and decoded) for utm_source/utm_medium/utm_campaign

#### 8. `no_required_utm`
- **Detection**: UTM params exist but not all 3 in same link
- **Weight**: 2 (High)
- **AI Logic**: Ensures utm_source + utm_medium + utm_campaign all in one link

#### 9. `has_base64_redirect`
- **Detection**: Contains base64-encoded redirect URLs
- **Weight**: 0 (Tracked but not weighted)
- **AI Logic**: Detects hidden/masked URLs in redirect parameters

### Detection Strategy

**Hybrid Approach**:
1. **AI Analysis**: Claude analyzes HTML and context
2. **Rule-Based Heuristics**: Regex patterns for phone, offer, unsubscribe
3. **Post-Processing**: Override AI with hard evidence
4. **Vision Fallback**: Image analysis when needed

**Why Hybrid?**
- AI provides context understanding
- Rules provide reliable pattern matching
- Post-processing ensures accuracy
- Vision catches text-in-images

---

## Advanced Features

### 1. Link Decoding

**Purpose**: Decode base64-encoded redirect URLs for better UTM detection

**Process**:
```python
# Example link: https://track.example.com?e=base64encodedurl
# Decodes to: https://www.example.com?utm_source=email&utm_medium=email
```

**Benefits**:
- Finds UTM parameters hidden in redirects
- Detects unsubscribe links in redirects
- More accurate issue detection

### 2. HTML Truncation

**Purpose**: Handle large emails efficiently

**Strategy**:
- If HTML > 17,000 chars: Keep first 12,000 + last 5,000
- Preserves header and footer (where important info often is)
- Reduces API costs and improves speed

### 3. Retry Logic

**Purpose**: Handle transient API errors

**Features**:
- 3 retry attempts
- Exponential backoff for rate limits (2^attempt seconds)
- Graceful handling of missing keys
- JSON validation

### 4. Error Handling

**Types Handled**:
- Authentication errors
- Rate limiting
- Invalid JSON responses
- Missing keys in response
- Network timeouts
- API errors

**Response**: Returns error details in result dictionary

### 5. Progress Tracking

**Features**:
- Real-time progress bar (tqdm)
- Success/failure counts
- Rate limit tracking
- Estimated time remaining

---

## Performance Considerations

### API Costs

- **Bedrock Pricing**: Pay per token (input + output)
- **Average Email**: ~5,000-10,000 input tokens
- **Response**: ~500 tokens
- **Cost per Email**: ~$0.01-0.02 (varies by model)

### Processing Speed

| Workers | Speed (emails/hour) | Time for 10K emails |
|---------|---------------------|---------------------|
| 1 | ~600-1,200 | 8-17 hours |
| 3 | ~1,700-3,300 | 3-6 hours |
| 5 | ~2,500-5,000 | 2-4 hours |
| 10 | ~5,000-10,000 | 1-2 hours |

**Note**: Higher workers may hit rate limits

### Memory Usage

- **Per Email**: ~1-5 MB (HTML + processing)
- **Total**: Scales with number of workers
- **Recommendation**: 3 workers for most use cases

---

## Comparison with Baseline

| Feature | GenAI (this script) | Baseline (rule-based) |
|---------|---------------------|----------------------|
| **Detection Method** | AI + Heuristics | Regex patterns |
| **Context Understanding** | ✅ Yes | ❌ No |
| **Speed** | Slower (API calls) | Faster (local) |
| **Cost** | ~$0.01-0.02/email | Free |
| **Accuracy** | Higher (context-aware) | Good (pattern-based) |
| **Image Analysis** | ✅ Yes (optional) | ❌ No |
| **Link Decoding** | ✅ Yes | ✅ Yes |

---

## Troubleshooting

### Common Issues

1. **Rate Limiting**
   - **Symptom**: "ThrottlingException" errors
   - **Solution**: Reduce `--workers` to 1-2

2. **Missing Keys in Response**
   - **Symptom**: Warnings about missing keys
   - **Solution**: Script handles automatically (defaults to False)

3. **No HTML Content**
   - **Symptom**: "WARN: No HTML content found"
   - **Solution**: Email may be text-only, skipped

4. **Authentication Errors**
   - **Symptom**: "AWS AUTHENTICATION ERROR"
   - **Solution**: Set up AWS credentials (see LOCAL_SETUP.md)

5. **High Costs**
   - **Symptom**: Unexpected AWS charges
   - **Solution**: Use `--limit` to test with small batches first

---

## Example Execution

```bash
$ python scripts/email_qa_system.py --limit 10 --workers 3

================================================================================
GENAI EMAIL DETECTION USING AWS BEDROCK
================================================================================
Model: us.anthropic.claude-sonnet-4-20250514-v1:0
Region: us-east-1
Processing limit: 10 emails
Parallel workers: 3
================================================================================
Found 10 email files to process

Processing emails with GenAI (using 3 parallel workers)...
Processing emails: 100%|████████████| 10/10 [00:45<00:00,  4.5s/email]

================================================================================
GENAI DETECTION SUMMARY
================================================================================
Total emails processed: 10
Successful detections: 10
Failed detections: 0

Emails with issues: 7 (70.0%)
Average issues per email: 2.3
Average weighted severity: 4.2

----------------------------------------
ISSUE BREAKDOWN
----------------------------------------
  [HIGH] no_subject: 1 emails (10.0%)
  [MEDIUM] no_first_name: 5 emails (50.0%)
  [MEDIUM] no_offer: 2 emails (20.0%)
  [HIGH] no_phone_number: 3 emails (30.0%)
  [CRITICAL] no_unsub_link: 0 emails (0.0%)
  [CRITICAL] has_broken_links: 1 emails (10.0%)
  [MEDIUM] no_utm: 1 emails (10.0%)
  [HIGH] no_required_utm: 4 emails (40.0%)

Results saved to: results/genai_detection_results.csv
GenAI detection summary saved to results/genai_detection_summary.md

GenAI detection completed successfully!
```

---

## Summary

The `email_qa_system.py` script is a sophisticated email quality analysis tool that:

1. **Fetches** emails from S3
2. **Analyzes** each email using Claude AI
3. **Detects** 9 specific quality issues
4. **Combines** AI insights with rule-based heuristics
5. **Calculates** severity scores
6. **Outputs** detailed CSV and summary reports

It's designed for production use with proper error handling, retry logic, and parallel processing capabilities.

