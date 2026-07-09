# Baseline Detection Analysis: Requirements Alignment & Step-by-Step Explanation

## Executive Summary

**`baseline_detection.py`** is a **pure rule-based/regex detection system** that serves as the baseline for comparing against the LLM-based approach. It uses deterministic pattern matching to detect email quality issues.

---

## Requirements Alignment Check

### ✅ **ALIGNED with Project Requirements**

The project requirements specify:
1. **"Develop and deploy a proof-of-value AI-driven email QA solution" - ✅ This is the baseline (non-AI) comparison
2. **"Demonstrate the AI's ability"** - ✅ Baseline provides comparison point
3. **"Structure, organize, and pre-process email content data"** - ✅ Uses file format conversion (.eml → HTML)
4. **"Identify and flag pre-defined errors"** - ✅ Detects 9 specific issue types

**Note**: The project requirements focus on AI capabilities, but having a baseline (rule-based) system is standard practice for comparison and validation.

---

## How `baseline_detection.py` Works: Step-by-Step

### **Phase 1: Initialization & Setup**

#### Step 1.1: Load Configuration
```python
# Lines 35-42: Import config
from config import (
    BUCKET_NAME, DATA_DIR, OFFER_STRONG_PATTERNS,
    PREFIX, RESULTS_DIR, VISUALIZATIONS_DIR
)
```

#### Step 1.2: Define Regex Patterns
```python
# Lines 68-93: Pre-defined regex patterns
FIRST_NAME_PATTERNS = [...]  # Patterns to detect first names
PHONE_PATTERN = r"1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"
UNSUB_PATTERN = r"\bunsubscribe\b"
UTM_PATTERN = r"(?:[?&]|^)utm_[a-zA-Z_]+="
REQUIRED_UTM_PARAMS = ["utm_source", "utm_medium", "utm_campaign"]
```

#### Step 1.3: Load Car Data
```python
# Lines 116-149: Load cars.csv and build detection patterns
cars_df = pd.read_csv(DATA_DIR / "cars.csv")
car_makes = cars_df["car_make"].dropna().unique().tolist()
car_models = cars_df["car_model"].dropna().unique().tolist()
# Build regex pattern for car brand/model detection
CAR_PATTERN = r"\b(" + "|".join(re.escape(term) for term in car_terms_sorted) + r")\b"
CAR_PATTERN_COMPILED = re.compile(CAR_PATTERN)  # Pre-compile for performance
```

#### Step 1.4: Define Issue Weights
```python
# Lines 96-113: Define severity weights for each issue type
ISSUE_WEIGHTS = {
    "no_unsub_link": 3,      # Critical
    "has_broken_links": 3,   # Critical
    "no_subject": 2,         # High
    "no_phone_number": 2,     # High
    # ... etc
}
```

---

### **Phase 2: Main Execution Flow**

#### Step 2.1: Entry Point (`if __name__ == "__main__"`)
```python
# Lines 1518-1531: Main execution
parser = argparse.ArgumentParser(...)
args = parser.parse_args()
email_analysis_df = run_eda(BUCKET_NAME, PREFIX, limit=args.limit)
baseline_detection_df = run_post_analysis(email_analysis_df)
```

**Flow**:
1. Parse command-line arguments (optional `--limit`)
2. Run EDA (Exploratory Data Analysis) → `run_eda()`
3. Run post-analysis (issue detection summary) → `run_post_analysis()`

---

### **Phase 3: EDA (Exploratory Data Analysis) - `run_eda()`**

#### Step 3.1: List Email Files from S3
```python
# Lines 649-657: List .eml files from S3
eml_keys = list_files(bucket_name, prefix, file_extension=".eml", limit=limit)
```

**What it does**:
- Scans S3 bucket with given prefix
- Finds all `.eml` files
- Returns list of S3 keys (file paths)

#### Step 3.2: Process Emails in Parallel
```python
# Lines 662-677: Parallel processing
with ThreadPoolExecutor(max_workers=max_workers) as executor:
    future_to_key = {
        executor.submit(process_single_email, key, bucket_name): key
        for key in eml_keys
    }
    for future in tqdm(as_completed(future_to_key), ...):
        result = future.result()
        if result is not None:
            all_email_data.append(result)
```

**What it does**:
- Uses `ThreadPoolExecutor` for parallel processing (up to 4 workers)
- Submits each email to `process_single_email()` function
- Collects results as they complete

#### Step 3.3: Process Single Email - `process_single_email()`
```python
# Lines 394-413: Process one email
def process_single_email(key: str, bucket_name: str) -> dict:
    # Step 1: Fetch email from S3
    eml_content_bytes = fetch_file(bucket_name, key)
    
    # Step 2: Extract headers
    email_info = parse_eml_content(eml_content_bytes)
    # Returns: {"from", "to", "subject", "date"}
    
    # Step 3: Extract HTML content
    html_body = extract_html_content(eml_content_bytes)
    
    # Step 4: Analyze HTML (main detection logic)
    html_analysis = analyze_html_content(html_body)
    
    # Step 5: Detect email blocks (structural elements)
    block_flags = detect_email_blocks(html_body, email_info.get("subject"))
    
    # Step 6: Combine all data
    email_info.update(html_analysis)
    email_info.update(block_flags)
    email_info["file_name"] = key.split("/")[-1]
    return email_info
```

**What it does**:
1. **Fetch**: Downloads `.eml` file from S3 as bytes
2. **Parse Headers**: Extracts email metadata (from, to, subject, date)
3. **Extract HTML**: Converts `.eml` to HTML string (file format conversion)
4. **Analyze HTML**: Runs main detection logic (see Phase 4)
5. **Detect Blocks**: Checks for structural email blocks (header, hero, body, footer, etc.)
6. **Combine**: Merges all results into single dictionary

---

### **Phase 4: HTML Analysis - `analyze_html_content()` (Core Detection Logic)**

This is the **heart of the baseline detection system**. It uses regex and pattern matching to detect issues.

#### Step 4.1: Initialize Analysis Dictionary
```python
# Lines 420-439: Initialize result structure
analysis = {
    "html_size_chars": 0,
    "num_links": 0,
    "num_images": 0,
    "all_links": [],
    "all_image_srcs": [],
    "alt_texts": [],
    "car_make_model": [],
    "no_first_name": False,
    "no_offer": False,
    "no_phone_number": False,
    "no_unsub_link": False,
    "has_broken_links": False,
    "no_utm": False,
    "no_required_utm": False,
    "has_base64_redirect": False,
}
```

#### Step 4.2: Parse HTML with BeautifulSoup
```python
# Lines 444-447: Parse HTML
try:
    soup = BeautifulSoup(html_body, "lxml")
except Exception:
    soup = BeautifulSoup(html_body, "html.parser")

body_text = soup.get_text()  # Extract plain text
```

**What it does**:
- Parses HTML into structured tree (BeautifulSoup)
- Extracts plain text content (removes HTML tags)

#### Step 4.3: Extract Links and Images
```python
# Lines 452-470: Extract links and images
links = soup.find_all("a", href=True)
for link in links:
    href = link["href"]
    analysis["all_links"].append(href)

images = soup.find_all("img")
for img in images:
    if "src" in img.attrs:
        analysis["all_image_srcs"].append(img["src"])
    if "alt" in img.attrs:
        analysis["alt_texts"].append(img["alt"])
```

**What it does**:
- Finds all `<a>` tags with `href` attributes
- Finds all `<img>` tags
- Collects link URLs, image sources, and alt text

#### Step 4.4: Detect Car Brands/Models (Bonus Feature)
```python
# Lines 472-508: Car brand detection
text_content = soup.get_text().lower()
found_makes = CAR_PATTERN_COMPILED.findall(text_content)

# If not enough matches, try fuzzy matching
if len(found_makes) < 3:
    words = text_content.split()
    for word in words:
        clean_word = re.sub(r"[^\w]", "", word)
        # Try exact match, then fuzzy match
        if clean_word in CAR_MAKES_MODELS_LOWER:
            found_makes.append(clean_word)
        elif len(clean_word) >= 4:
            brand_matches = fuzzy_match_car_terms(...)
            if similarity >= 0.85:
                found_makes.append(best_match)
```

**What it does**:
- Uses pre-compiled regex pattern to find car brands/models in text
- Falls back to fuzzy matching if not enough exact matches
- This is a **bonus feature** (not part of core issue detection)

#### Step 4.5: Detect Offer (Issue #1)
```python
# Lines 510-524: Offer detection
text_content = soup.get_text().lower()
alt_texts_lower = " ".join([(img.get("alt") or "").lower() for img in images])
link_texts_lower = " ".join([(a.get_text() or "").lower() for a in links])
combined_offer_text = " ".join([text_content, alt_texts_lower, link_texts_lower])

has_offer_cues = any(
    re.search(rx, combined_offer_text) for rx in OFFER_STRONG_PATTERNS
)

if not has_offer_cues:
    analysis["no_offer"] = True
    issues.append("no_offer")
```

**What it does**:
- Combines text from body, alt text, and link text
- Searches for offer patterns (from `OFFER_STRONG_PATTERNS` in config)
- If no matches → flags `no_offer = True`

#### Step 4.6: Detect Phone Number (Issue #2)
```python
# Lines 526-540: Phone detection
has_phone_text = re.search(PHONE_PATTERN, text_content)
# PHONE_PATTERN = r"1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"

has_phone_in_links = False
for link in links:
    href = str(link.get("href", "")).lower()
    if "tel:" in href:
        has_phone_in_links = True
        break

has_phone = has_phone_text or has_phone_in_links
if not has_phone:
    analysis["no_phone_number"] = True
```

**What it does**:
- Searches text content with regex pattern for phone numbers
- Also checks for `tel:` links (e.g., `tel:+18885550123`)
- If neither found → flags `no_phone_number = True`

#### Step 4.7: Detect Unsubscribe Link (Issue #3)
```python
# Lines 542-553: Unsubscribe detection
has_unsub_text = re.search(UNSUB_PATTERN, text_content, re.IGNORECASE)
# UNSUB_PATTERN = r"\bunsubscribe\b"

has_unsub_link = False
for link in links:
    link_text = link.get_text().lower()
    if re.search(UNSUB_PATTERN, link_text, re.IGNORECASE):
        has_unsub_link = True
        break

if not (has_unsub_text and has_unsub_link):
    analysis["no_unsub_link"] = True
```

**What it does**:
- Searches for "unsubscribe" text in body
- Searches for "unsubscribe" in link text
- **Requires BOTH** text and link → flags `no_unsub_link = True` if either missing

#### Step 4.8: Detect Broken Links (Issue #4)
```python
# Lines 555-578: Broken link detection
broken_links = []
placeholder_patterns = ["#", "javascript:void(0)", "void(0)", "javascript:;"]

for link in analysis["all_links"]:
    is_broken = False
    
    if not link or str(link).strip() == "":
        is_broken = True
    elif any(placeholder in str(link).lower() for placeholder in placeholder_patterns):
        is_broken = True
    # Optional: check_link_reachability (disabled by default - slow)
    
    if is_broken:
        broken_links.append(link)

if broken_links:
    analysis["has_broken_links"] = True
```

**What it does**:
- Checks for empty links
- Checks for placeholder links (`#`, `javascript:void(0)`, etc.)
- Optional: Can check if links are reachable (disabled by default - slow)
- If any broken links found → flags `has_broken_links = True`

#### Step 4.9: Detect Base64 Redirect URLs (Issue #5 - Tracking Only)
```python
# Lines 580-588: Base64 redirect detection
has_base64_redirect = False
for link in analysis["all_links"]:
    link_str = str(link)
    decoded = decode_redirect_url(link_str)
    if decoded:
        has_base64_redirect = True
        break

analysis["has_base64_redirect"] = has_base64_redirect
```

**What it does**:
- Checks each link for base64-encoded redirect parameters
- Uses `decode_redirect_url()` to decode URLs (checks `?e=`, `?url=`, `?destination=`, etc.)
- If any decoded → flags `has_base64_redirect = True`
- **Note**: This is tracked but not weighted (not in `ISSUE_WEIGHTS`)

#### Step 4.10: Detect UTM Parameters (Issues #6 & #7)
```python
# Lines 590-614: UTM detection
has_utm = False
found_utm_params = set()

for link in analysis["all_links"]:
    link_str = str(link).lower()
    if re.search(UTM_PATTERN, link_str):
        # UTM_PATTERN = r"(?:[?&]|^)utm_[a-zA-Z_]+="
        has_utm = True
        utm_matches = re.findall(r"utm_[a-zA-Z_]+=", link_str)
        for match in utm_matches:
            found_utm_params.add(match.rstrip("="))
    
    # Also check decoded redirect URL
    decoded = decode_redirect_url(str(link))
    if decoded:
        decoded_lower = decoded.lower()
        if re.search(UTM_PATTERN, decoded_lower):
            has_utm = True
            # ... same logic

if not has_utm:
    analysis["no_utm"] = True
```

**What it does**:
- Searches all links for UTM parameters (e.g., `?utm_source=...`)
- Also checks decoded redirect URLs
- If no UTM found anywhere → flags `no_utm = True`

```python
# Lines 616-639: Required UTM detection
has_required_utm = False
for link in analysis["all_links"]:
    link_str = str(link).lower()
    link_has_all_required = all(
        f"{param}=" in link_str for param in REQUIRED_UTM_PARAMS
    )
    # REQUIRED_UTM_PARAMS = ["utm_source", "utm_medium", "utm_campaign"]
    
    if link_has_all_required:
        has_required_utm = True
        break
    
    # Also check decoded redirect URL
    decoded = decode_redirect_url(str(link))
    if decoded:
        # ... same logic

if not has_required_utm:
    analysis["no_required_utm"] = True
```

**What it does**:
- Checks if **any single link** contains all 3 required UTM parameters
- Also checks decoded redirect URLs
- If no link has all 3 → flags `no_required_utm = True`

---

### **Phase 5: Block Detection - `detect_email_blocks()`**

#### Step 5.1: Check Subject
```python
# Lines 357-359: Subject check
if not subject or not str(subject).strip():
    blocks["no_subject"] = True
```

#### Step 5.2: Check Structural Blocks (Content Codes)
```python
# Lines 369-389: Content code pattern matching
html_lower = html_body.lower()

# Header: COV.WEL.T00.F1.*
if not re.search(r"cov\.wel\.t00\.f1\.[a-z0-9]", html_lower):
    blocks["no_header"] = True

# Hero: COV.WEL.T0[0-9].G1.*
if not re.search(r"cov\.wel\.t0[0-9]\.g1\.[a-z0-9]", html_lower):
    blocks["no_hero"] = True

# Body: COV.WEL.T0[0-9].(H1|I1|J1|K1).*
if not re.search(r"cov\.wel\.t0[0-9]\.(h1|i1|j1|k1)\.[a-z0-9]", html_lower):
    blocks["no_body"] = True

# View Online: COV.WEL.T0[0-9].A1.*
if not re.search(r"cov\.wel\.t0[0-9]\.a1\.[a-z0-9]", html_lower):
    blocks["no_view_online"] = True

# Footer: COV.WEL.T00.(W1|X1|Y1).*
if not re.search(r"cov\.wel\.t00\.(w1|x1|y1)\.[a-z0-9]", html_lower):
    blocks["no_footer"] = True
```

**What it does**:
- Uses regex to search for content codes in HTML
- Each block has a specific pattern (e.g., `COV.WEL.T00.F1.*` for header)
- If pattern not found → flags missing block

---

### **Phase 6: First Name Detection (Post-Processing)**

#### Step 6.1: Check Subject, To Email, and Body Text
```python
# Lines 691-716: First name detection (in run_eda)
subject = str(row["subject"])
to_email = str(row["to"])
body_text = str(row["body_text"]) if pd.notna(row["body_text"]) else ""

has_first_name = (
    has_name_in_text(subject, FIRST_NAME_PATTERNS)
    or has_name_in_text(to_email, FIRST_NAME_PATTERNS)
    or has_name_in_text(body_text, FIRST_NAME_PATTERNS, max_chars=500)
)

if not has_first_name:
    df.at[idx, "no_first_name"] = True
```

**What it does**:
- Checks subject line, "To" email address, and first 500 chars of body
- Uses `FIRST_NAME_PATTERNS` regex patterns
- If no match in any location → flags `no_first_name = True`

---

### **Phase 7: Post-Analysis - `run_post_analysis()`**

#### Step 7.1: Calculate Weighted Severity
```python
# Lines 997: Calculate severity score
df["weighted_severity"] = df.apply(calculate_weighted_severity, axis=1)

def calculate_weighted_severity(row: pd.Series) -> int:
    total_weight = 0
    for issue_col, weight in ISSUE_WEIGHTS.items():
        if issue_col in row and row[issue_col]:
            total_weight += weight
    return total_weight
```

**What it does**:
- For each email, sums up weights of all detected issues
- Example: `no_unsub_link (3) + no_phone_number (2) = 5 severity`

#### Step 7.2: Generate Summary Statistics
```python
# Lines 999-1030: Calculate statistics
total_emails = len(df)
emails_with_issues = (df["num_issues"] > 0).sum()
avg_issues = df["num_issues"].mean()
avg_weighted_severity = df["weighted_severity"].mean()
```

#### Step 7.3: Generate Visualizations
```python
# Lines 1258-1469: Create charts
# - Email quality distribution (pie chart)
# - Top issues bar chart
# - Weighted severity histogram
# - Block completeness bar chart
```

#### Step 7.4: Save Results
```python
# Lines 1471-1504: Save CSV and markdown summary
df_with_issues[final_columns].to_csv(output_csv, index=False)
# Saves to: baseline_detection_results.csv
```

---

## Summary: Complete Flow Diagram

```
1. INITIALIZATION
   ├─ Load config (patterns, weights, car data)
   ├─ Pre-compile regex patterns
   └─ Initialize S3 client

2. MAIN EXECUTION
   ├─ run_eda()
   │   ├─ List .eml files from S3
   │   ├─ Parallel processing (ThreadPoolExecutor)
   │   │   └─ process_single_email()
   │   │       ├─ Fetch .eml from S3
   │   │       ├─ parse_eml_content() → Extract headers
   │   │       ├─ extract_html_content() → Convert .eml to HTML
   │   │       ├─ analyze_html_content() → MAIN DETECTION
   │   │       │   ├─ Parse HTML (BeautifulSoup)
   │   │       │   ├─ Extract links & images
   │   │       │   ├─ Detect car brands (bonus)
   │   │       │   ├─ Detect offer (regex)
   │   │       │   ├─ Detect phone (regex + tel: links)
   │   │       │   ├─ Detect unsubscribe (regex in text + links)
   │   │       │   ├─ Detect broken links (pattern matching)
   │   │       │   ├─ Detect base64 redirects (URL decoding)
   │   │       │   ├─ Detect UTM (regex in links + decoded URLs)
   │   │       │   └─ Detect required UTM (all 3 in one link)
   │   │       └─ detect_email_blocks() → Structural blocks
   │   │           └─ Content code pattern matching (regex)
   │   ├─ First name detection (post-processing)
   │   └─ Save EDA results
   │
   └─ run_post_analysis()
       ├─ Calculate weighted severity scores
       ├─ Generate summary statistics
       ├─ Generate visualizations
       └─ Save final results (CSV + markdown)
```

---

## Key Characteristics

### ✅ **Pure Rule-Based**
- No AI/LLM involved
- All detection uses regex patterns and deterministic logic
- Fast and predictable

### ✅ **Deterministic**
- Same input → same output (no randomness)
- Easy to debug and test

### ✅ **Comprehensive**
- Detects 9 core issues
- Detects 6 structural blocks
- Bonus: Car brand/model detection

### ✅ **Performance-Optimized**
- Pre-compiled regex patterns
- Parallel processing (ThreadPoolExecutor)
- Cached link reachability checks (lru_cache)

---

## Requirements Alignment Summary

| Requirement | Baseline Detection Status |
|----------------|---------------------------|
| File format conversion (.eml → HTML) | ✅ `extract_html_content()` |
| Pre-process email content | ✅ BeautifulSoup parsing |
| Identify pre-defined errors | ✅ 9 issue types detected |
| Structured output | ✅ CSV + markdown reports |
| Comparison baseline | ✅ Provides baseline for LLM comparison |

**Conclusion**: `baseline_detection.py` is **fully aligned** with project requirements and serves as the deterministic baseline for comparing against the LLM-based approach.

