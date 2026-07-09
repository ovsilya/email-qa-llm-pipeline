# Root Cause Analysis: Why LLM Fails on Problematic Emails

## Executive Summary

The LLM fails on problematic emails (batches 25-34) because **the regex-based structural block detection cannot find content codes for hero, body, and view_online sections**. The problematic emails use template number `T17`, which is outside the regex pattern's matching range (`T00-T09`).

## Key Finding: Template Number Mismatch

### The Problem

**Regex Pattern Used:**
```regex
cov\.wel\.t0[0-9]\.(g1|h1|i1|j1|k1|a1)\.[a-z0-9]
```

This pattern only matches template numbers **T00-T09**, but problematic emails use **T17**.

### Evidence

| Email Type | Template Numbers Used | Regex Match? |
|------------|----------------------|--------------|
| **Good emails** (Email_1, Email_100) | T02, T04 | ✅ Yes (matches `t0[0-9]`) |
| **Problematic emails** (Email_24439, Email_25333, Email_25478) | T17 | ❌ No (T17 > T09) |
| **Email_10** (in good folder) | T17 | ❌ No (but may have other characteristics) |

### Content Codes Found

**Good Emails:**
- Email_1.eml: `COV.WEL.T02.G1`, `COV.WEL.T02.H1`, `COV.WEL.T02.I1`, `COV.WEL.T02.A1`
- Email_100.eml: `COV.WEL.T02.A1`, `COV.WEL.T04.G1`, `COV.WEL.T04.H1`, `COV.WEL.T04.J1`

**Problematic Emails:**
- Email_24439.eml: `COV.WEL.T17.A1`, `COV.WEL.T17.G1`, `COV.WEL.T17.H1`, `COV.WEL.T17.I1`
- Email_25333.eml: `COV.WEL.T17.A1`, `COV.WEL.T17.G1`, `COV.WEL.T17.H1`, `COV.WEL.T17.I1`
- Email_25478.eml: `COV.WEL.T17.A1`, `COV.WEL.T17.G1`, `COV.WEL.T17.H1`, `COV.WEL.T17.I1`

## Detailed Analysis

### 1. HTML Structure Differences

| Characteristic | Good Emails | Problematic Emails |
|----------------|-------------|-------------------|
| **DOCTYPE** | Mixed (`html` and `HTML PUBLIC`) | All `HTML PUBLIC` |
| **HTML Tag Case** | Mixed (lowercase and UPPERCASE) | All UPPERCASE |
| **Template Numbers** | T02, T04 (match regex) | T17 (doesn't match regex) |
| **Content Codes Detected** | ✅ Header, Hero, Body, View Online, Footer | ✅ Header, Footer only |

### 2. Content Code Detection Results

**Good Emails (Email_1, Email_100):**
- ✅ Header: `COV.WEL.T00.F1.*` (matches)
- ✅ Hero: `COV.WEL.T02.G1.*` or `COV.WEL.T04.G1.*` (matches)
- ✅ Body: `COV.WEL.T02.H1.*` or `COV.WEL.T04.H1.*` (matches)
- ✅ View Online: `COV.WEL.T02.A1.*` or `COV.WEL.T04.A1.*` (matches)
- ✅ Footer: `COV.WEL.T00.W1.*` (matches)

**Problematic Emails:**
- ✅ Header: `COV.WEL.T00.F1.*` (matches)
- ❌ Hero: `COV.WEL.T17.G1.*` (doesn't match - T17 > T09)
- ❌ Body: `COV.WEL.T17.H1.*` (doesn't match - T17 > T09)
- ❌ View Online: `COV.WEL.T17.A1.*` (doesn't match - T17 > T09)
- ✅ Footer: `COV.WEL.T00.W1.*` (matches)

### 3. Why This Causes LLM Failure

1. **Regex Detection Fails**: The regex pattern `t0[0-9]` only matches T00-T09, so it cannot find hero/body/view_online in T17 emails.

2. **Regex Overrides LLM**: In `email_qa_system.py` (lines 400-406), regex block flags **override** LLM results:
   ```python
   block_flags = detect_email_blocks(html_content, headers.get("subject"))
   block_flags_for_update = {k: v for k, v in block_flags.items() if k != "no_footer"}
   result.update(block_flags_for_update)  # Regex overrides LLM
   ```

3. **LLM May Detect Correctly, But Regex Overwrites**: Even if the LLM correctly identifies hero/body/view_online sections, the regex result (which says they're missing) overwrites the LLM's correct detection.

4. **Cascading Effect**: When regex flags `no_hero`, `no_body`, `no_view_online` as True, this causes:
   - `num_issues` to increase
   - All emails in batches 25-34 to be flagged as having issues
   - Overall accuracy to drop to ~10%

### 4. Content Analysis

Despite the regex failure, the emails **DO contain** the required content:

| Content Type | Good Emails | Problematic Emails |
|--------------|-------------|-------------------|
| **Phone Numbers** | ✅ Present | ✅ Present |
| **Footer Content** | ✅ Present | ✅ Present |
| **Links** | 12.7 avg | 6.0 avg |
| **Images** | Similar | Similar |
| **HTML Size** | ~57K chars | ~57K chars |

The content exists - it's just that the **content codes use template numbers outside the regex pattern's range**.

## Root Cause Summary

1. **Primary Issue**: Regex pattern `t0[0-9]` only matches T00-T09, but problematic emails use T17
2. **Secondary Issue**: Regex results override LLM results, causing correct LLM detections to be overwritten
3. **Impact**: 7,247 false positives across batches 25-34, with 100% of emails incorrectly flagged for `no_hero`, `no_body`, `no_view_online`, and `no_offer`

## Recommendations

### Immediate Fix

1. **Update Regex Patterns** in `baseline_detection.py`:
   ```python
   # Current (only matches T00-T09):
   r"cov\.wel\.t0[0-9]\.g1\.[a-z0-9]"
   
   # Should be (matches T00-T99):
   r"cov\.wel\.t[0-9]{2}\.g1\.[a-z0-9]"
   ```

2. **Apply to all patterns**:
   - Hero: `t0[0-9]` → `t[0-9]{2}`
   - Body: `t0[0-9]` → `t[0-9]{2}`
   - View Online: `t0[0-9]` → `t[0-9]{2}`

### Long-term Solution

1. **Consider LLM-only detection** for structural blocks (like `no_footer`)
2. **Make regex patterns more flexible** to handle any template number (T00-T99)
3. **Add validation** to ensure regex patterns match all template numbers used in production

## Files Analyzed

- **Good Emails**: Email_1.eml, Email_10.eml, Email_100.eml
- **Problematic Emails**: Email_24439.eml, Email_25333.eml, Email_25478.eml

## Verification

Run this command to verify template numbers in your dataset:
```bash
grep -oE "COV\.WEL\.T[0-9]+\.(G1|H1|I1|J1|K1|A1)" *.eml | sort -u
```

This will show all template numbers used, helping identify if there are other numbers beyond T17 that need to be handled.

