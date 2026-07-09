# Issue Detection Methods: LLM vs Regex

## Overview

The email QA system uses a **hybrid approach** combining LLM-based detection with regex-based structural block detection.

## Detection Methods

### **Regex-Based Detection (Structural Blocks)**

These issues are detected using regex patterns that search for specific content codes in the HTML:

1. **`no_subject`** - Regex checks if subject line is missing/empty
2. **`no_header`** - Regex searches for `cov.wel.t00.f1.*` pattern
3. **`no_hero`** - Regex searches for `cov.wel.t0[0-9].g1.*` pattern
4. **`no_body`** - Regex searches for `cov.wel.t0[0-9].(h1|i1|j1|k1).*` pattern
5. **`no_view_online`** - Regex searches for `cov.wel.t0[0-9].a1.*` pattern

**Note:** `no_footer` was previously detected by regex but is now **LLM-only** (see below).

**Implementation:** `detect_email_blocks()` function in `baseline_detection.py`

---

### **LLM-Only Detection**

These issues are detected exclusively by the LLM (Claude via AWS Bedrock) by analyzing the raw .eml file content:

1. **`no_from`** - LLM checks if "From:" header is missing, empty, or contains fake/invalid sender names/domains
2. **`no_footer`** - LLM analyzes HTML body to detect missing footer section (company info, address, phone, website)
3. **`no_first_name`** - LLM checks for personalization (first name in subject, to field, or body)
4. **`no_offer`** - LLM searches for offer details, deals, discounts, promo codes, or pricing (excludes free trials)
5. **`no_phone_number`** - LLM searches for phone numbers in text, links, alt text, and tel: links
6. **`no_unsub_link`** - LLM checks for unsubscribe links in headers, link text, href values, and decoded redirect URLs
7. **`has_broken_links`** - LLM identifies broken, empty, or placeholder links
8. **`no_utm`** - LLM searches for UTM parameters in links and decoded redirect URLs
9. **`no_required_utm`** - LLM checks for required UTM parameters (utm_source, utm_medium, utm_campaign)
10. **`has_base64_redirect`** - LLM detects base64-encoded redirect parameters in links

**Implementation:** `detect_issues_with_genai()` function in `email_qa_system.py` using `detection_prompt_v4.txt`

---

## How They Are Combined

In `email_qa_system.py` (lines 394-410):

1. **LLM issues are set first** from the GenAI response
2. **Regex block flags are then applied**, but:
   - `no_footer` is **excluded** from regex results (line 405)
   - Other block flags (`no_subject`, `no_header`, `no_hero`, `no_body`, `no_view_online`) **override** LLM results
3. **Final result** uses:
   - Regex for structural blocks (except `no_footer`)
   - LLM for all other issues (including `no_footer`)

---

## Summary Table

| Issue | Detection Method | Notes |
|-------|-----------------|-------|
| `no_subject` | **Regex** | Overrides LLM result |
| `no_from` | **LLM Only** | Checks for missing/invalid From header |
| `no_header` | **Regex** | Overrides LLM result |
| `no_hero` | **Regex** | Overrides LLM result |
| `no_body` | **Regex** | Overrides LLM result |
| `no_view_online` | **Regex** | Overrides LLM result |
| `no_footer` | **LLM Only** | Previously regex, now LLM-only |
| `no_first_name` | **LLM Only** | Personalization detection |
| `no_offer` | **LLM Only** | Content analysis (excludes free trials) |
| `no_phone_number` | **LLM Only** | Searches multiple locations |
| `no_unsub_link` | **LLM Only** | Checks headers, links, redirects |
| `has_broken_links` | **LLM Only** | Link validation |
| `no_utm` | **LLM Only** | UTM parameter detection |
| `no_required_utm` | **LLM Only** | Required UTM parameter validation |
| `has_base64_redirect` | **LLM Only** | Base64 redirect detection (not weighted) |

---

## Why This Hybrid Approach?

- **Regex for structural blocks**: Fast, reliable pattern matching for known content codes
- **LLM for content analysis**: Better at understanding context, parsing HTML, decoding URLs, and detecting semantic issues
- **`no_footer` moved to LLM**: Regex was too rigid and had 0% recall; LLM can better understand footer content structure

