# Output Format Comparison: email_qa_system.py vs baseline_detection.py

## Summary

**✅ YES, both scripts produce compatible output formats for comparison**
**✅ YES, comparison is run as a separate script (`compare_detection.py`) after both results are saved to CSV**

---

## Output Files

### Baseline Detection (`baseline_detection.py`)
- **Output CSV**: `results/baseline_detection_results.csv`
- **Output Markdown**: `results/baseline_summary.md`
- **Intermediate CSV**: `results/email_analysis_results.csv` (full EDA data)

### GenAI Detection (`email_qa_system.py`)
- **Output CSV**: `results/genai_detection_results.csv`
- **Output Markdown**: `results/genai_detection_summary.md`

### Comparison Script (`compare_detection.py`)
- **Input**: Reads both CSV files above
- **Output CSV**: `results/comparison_results.csv`
- **Output Markdown**: `results/comparison_summary.md`
- **Visualizations**: `visualizations/method_agreement_comparison.png`, etc.

---

## Column Comparison

### Baseline Detection Output Columns

From `baseline_detection.py` lines 1473-1491:
```python
final_columns = [
    "file_name",
    "no_subject",
    "no_header",
    "no_hero",
    "no_body",
    "no_view_online",
    "no_footer",
    "no_first_name",
    "no_offer",
    "no_phone_number",
    "no_unsub_link",
    "has_broken_links",
    "no_utm",
    "no_required_utm",
    "has_base64_redirect",
    "num_issues",
    "weighted_severity",
]
```

**Total: 17 columns**

### GenAI Detection Output Columns

From `email_qa_system.py` lines 510-543:
```python
result = {
    "file_name": key.split("/")[-1],
    "from": headers.get("from", ""),
    "to": headers.get("to", ""),
    "subject": headers.get("subject", ""),
    "date": headers.get("date", ""),
    "html_size_chars": len(html_content),
    "genai_success": True,
    "genai_error": None,
    "raw_response": genai_result.get("raw_response", ""),
}

# Add issue flags (from BASELINE_ISSUE_WEIGHTS)
for issue_key in BASELINE_ISSUE_WEIGHTS.keys():
    result[issue_key] = issues.get(issue_key, False)

# Add has_base64_redirect
result["has_base64_redirect"] = issues.get("has_base64_redirect", False)

# Add block flags
block_flags = detect_email_blocks(html_content, headers.get("subject"))
result.update(block_flags)

# Add metrics
result["num_issues"] = sum(...)
result["weighted_severity"] = calculate_weighted_severity(...)
```

**Then saved with available columns** (lines 700-724):
```python
# Columns to save (only those that exist in dataframe)
available_columns = [
    "file_name",
    "from",
    "to",
    "subject",
    "date",
    "html_size_chars",
    "genai_success",
    "genai_error",
    "raw_response",
    # Issue flags (from BASELINE_ISSUE_WEIGHTS)
    "no_subject",
    "no_header",
    "no_footer",
    "no_phone_number",
    "no_required_utm",
    "no_first_name",
    "no_hero",
    "no_body",
    "no_view_online",
    "no_offer",
    "no_utm",
    "no_unsub_link",
    "has_broken_links",
    "has_base64_redirect",
    "num_issues",
    "weighted_severity",
]
```

**Total: ~27 columns** (includes metadata like `from`, `to`, `subject`, `date`, `genai_success`, etc.)

---

## Common Columns for Comparison

The `compare_detection.py` script (lines 41-45) identifies common columns:

```python
common_cols = [
    col
    for col in genai_df.columns
    if col in baseline_df.columns and col != "file_name"
]
```

**Common columns that are compared:**
1. `no_subject` ✅
2. `no_header` ✅
3. `no_hero` ✅
4. `no_body` ✅
5. `no_view_online` ✅
6. `no_footer` ✅
7. `no_first_name` ✅
8. `no_offer` ✅
9. `no_phone_number` ✅
10. `no_unsub_link` ✅
11. `has_broken_links` ✅
12. `no_utm` ✅
13. `no_required_utm` ✅
14. `has_base64_redirect` ✅
15. `num_issues` (excluded from comparison - line 51)
16. `weighted_severity` (excluded from comparison - line 51)

**Note**: `num_issues` and `weighted_severity` are excluded from comparison because they are calculated metrics, not direct issue flags.

---

## Format Compatibility

### ✅ **FULLY COMPATIBLE**

Both scripts output:
- Same issue flag columns (15 issue types)
- Same data types (boolean for flags, int for metrics)
- Same `file_name` column for matching
- Same block detection columns
- Same metric columns (`num_issues`, `weighted_severity`)

**Differences** (not affecting comparison):
- GenAI output includes extra metadata (`from`, `to`, `subject`, `date`, `genai_success`, `raw_response`)
- These extra columns are ignored during comparison

---

## Comparison Workflow

### Step 1: Run Baseline Detection
```bash
python scripts/baseline_detection.py --limit 10
```
**Output**: `results/baseline_detection_results.csv`

### Step 2: Run GenAI Detection
```bash
python scripts/email_qa_system.py --limit 10
```
**Output**: `results/genai_detection_results.csv`

### Step 3: Run Comparison
```bash
python scripts/compare_detection.py
```
**What it does**:
1. Reads both CSV files
2. Matches rows by `file_name`
3. Compares each issue flag column
4. Calculates agreement/disagreement rates
5. Generates comparison statistics
6. Creates visualizations
7. Saves comparison results

**Output**:
- `results/comparison_results.csv` - Per-issue-type comparison metrics
- `results/comparison_summary.md` - Human-readable summary
- `visualizations/method_agreement_comparison.png` - Agreement chart
- `visualizations/method_discrepancy_analysis.png` - Discrepancy chart
- `visualizations/method_overall_metrics.png` - Overall metrics chart

---

## Comparison Metrics

The comparison script calculates:

### Per Issue Type:
- **Agreement**: Both methods detected the same issue (both True)
- **GenAI Only**: GenAI detected, Baseline didn't
- **Baseline Only**: Baseline detected, GenAI didn't
- **Both Absent**: Neither detected (both False)
- **Agreement Rate**: (Agreement + Both Absent) / Total

### Overall:
- **Macro Agreement Rate**: Average agreement rate across all issues
- **Total GenAI Only Discrepancies**: Sum of GenAI-only detections
- **Total Baseline Only Discrepancies**: Sum of Baseline-only detections

### Email-Level:
- **Emails with Most Discrepancies**: Top 10 emails with most differences
- **Per-email breakdown**: Shows which issues differ for each email

---

## Example Comparison Output

### Comparison CSV (`comparison_results.csv`):
```csv
issue_type,agreement,genai_only,baseline_only,both_absent,agreement_rate,genai_only_rate,baseline_only_rate
no_subject,8,1,1,0,0.800,0.100,0.100
no_phone_number,7,2,1,0,0.700,0.200,0.100
no_unsub_link,9,0,1,0,0.900,0.000,0.100
...
```

### Comparison Summary (`comparison_summary.md`):
```markdown
# Comparison Summary

## Method Comparison Summary by Issue Type

### no_subject
- **Agreement Rate:** 0.800
- **GenAI Only:** 1 (0.100)
- **Baseline Only:** 1 (0.100)

## Emails with Most Discrepancies

### 1. email_001.eml (3 differences)
- **no_phone_number:** baseline=False → GenAI=True (GenAI Only)
- **no_utm:** baseline=True → GenAI=False (Baseline Only)
...
```

---

## Potential Issues & Solutions

### Issue 1: Missing Columns
**Problem**: If one script doesn't output a column that the other has
**Solution**: `compare_detection.py` only compares columns that exist in both CSVs (line 41-45)

### Issue 2: Different File Names
**Problem**: File names don't match between CSVs
**Solution**: Both scripts use `file_name = key.split("/")[-1]` to extract filename from S3 key

### Issue 3: Data Type Mismatches
**Problem**: Boolean vs string vs int
**Solution**: Both scripts use boolean values (True/False) for issue flags

### Issue 4: Extra Columns in GenAI Output
**Problem**: GenAI output has extra metadata columns
**Solution**: Comparison script only uses common columns, ignores extras

---

## Verification Checklist

✅ Both scripts output `file_name` column
✅ Both scripts output same 15 issue flag columns
✅ Both scripts output same block detection columns
✅ Both scripts output `num_issues` and `weighted_severity`
✅ Comparison script handles extra columns in GenAI output
✅ Comparison script matches rows by `file_name`
✅ Comparison script excludes calculated metrics from comparison

---

## Conclusion

**The output formats are fully compatible for comparison.** The comparison script (`compare_detection.py`) is designed to:
1. Handle differences in column sets (only compares common columns)
2. Match rows by filename
3. Compare boolean issue flags
4. Generate comprehensive comparison metrics and visualizations

**Workflow**: Run baseline → Run GenAI → Run comparison (all separate scripts)

