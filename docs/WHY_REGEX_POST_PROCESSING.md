# Why Regex Post-Processing? Understanding the Hybrid Approach

## Quick Answer

**Yes, LLM returns booleans**, but regex post-processing is used to **override LLM mistakes** when regex finds "hard evidence" (definitive pattern matches).

**Why?** Because:
1. **Regex is deterministic** - If it finds a phone number pattern, it's definitely there
2. **LLM can miss things** - Especially structured data like phone numbers, URLs
3. **Regex is faster** - Runs locally, no API call needed
4. **Best of both worlds** - LLM for context, regex for reliability

---

## What the LLM Returns

### LLM Output Format

The LLM returns a JSON object with **9 boolean flags**:

```json
{
  "no_subject": false,
  "no_first_name": true,
  "no_offer": false,
  "no_phone_number": true,      // ← LLM might say "true" (missing)
  "no_unsub_link": false,
  "has_broken_links": false,
  "no_utm": false,
  "no_required_utm": true,
  "has_base64_redirect": false
}
```

**Each boolean means**: `true` = issue exists (missing/broken), `false` = no issue (present/correct)

---

## What Regex Processes (Post-Processing)

Regex runs **before** the LLM call (for speed), but the results are used **after** the LLM response (to override).

### 1. Phone Number Detection

```python
# Lines 254-255: Regex finds phone numbers
combined_phone_text = " ".join([text_body_lower, alt_texts_lower, link_texts_lower])
has_phone_text = bool(re.search(PHONE_PATTERN_IMPROVED, combined_phone_text))
# Pattern: r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"

# Also checks for tel: links
has_tel_link = any(str(a.get("href", "")).lower().startswith("tel:") for a in links)

# Post-processing (Lines 356-357): Override LLM if regex found phone
if has_phone_text or has_tel_link:
    result["no_phone_number"] = False  # Override: phone IS present
```

**What it processes**:
- Body text: `"Call us at (888) 555-0123"`
- Alt text: `"Phone: 888-555-0123"`
- Link text: `"Call Now"`
- `tel:` links: `<a href="tel:+18885550123">`

**Why override?** If regex finds a phone number pattern, it's **definitively there**. LLM might miss it if:
- Phone is in an image (regex checks alt text)
- Phone is formatted unusually
- Phone is in a link (`tel:`)

### 2. Offer Detection

```python
# Lines 245-252: Regex finds offers
has_offer_strong_cues = any(re.search(rx, combined_offer_text) for rx in OFFER_STRONG_PATTERNS)
# Patterns: r"\$\d+", r"\b\d{1,3}%\b", r"\bfree\s+\d+\s+months\b"

# Post-processing (Lines 362-363): Override LLM if regex found strong offer cues
if has_offer_strong_cues:
    result["no_offer"] = False  # Override: offer IS present
```

**What it processes**:
- Prices: `"$9.99 per month"`, `"Save $50"`
- Percentages: `"25% off"`, `"50% discount"`
- Free trials: `"3 months free"`, `"free trial"`
- Alt text: `"Special Offer: 50% Off"`
- Link text: `"Get 3 Months Free"`

**Why override?** Strong offer patterns (prices, percentages) are **definitive**. LLM might:
- Miss offers in alt text or link text
- Be too conservative (not recognize "3 months free" as an offer)
- Get confused by formatting

### 3. Unsubscribe Detection

```python
# Lines 258-259, 263, 276: Regex finds unsubscribe
has_unsub_text = bool(re.search(UNSUB_PATTERN, combined_unsub_text, re.IGNORECASE))
# Pattern: r"\bunsubscribe\b"

has_unsub_link_text = any(re.search(UNSUB_PATTERN, (a.get_text() or "").lower(), re.IGNORECASE) for a in links)
has_unsub_in_decoded = any(re.search(UNSUB_PATTERN, d.lower(), re.IGNORECASE) for _, d in decoded_pairs)

# Post-processing (Lines 359-360): Override LLM if regex found unsubscribe
if has_unsub_text or has_unsub_link_text or has_unsub_in_decoded:
    result["no_unsub_link"] = False  # Override: unsubscribe IS present
```

**What it processes**:
- Body text: `"Click here to unsubscribe"`
- Link text: `"Unsubscribe"`
- Decoded redirect URLs: `"https://.../unsubscribe"`
- Alt text: `"Unsubscribe link"`

**Why override?** Unsubscribe is **critical** (legal requirement). Regex is more reliable for:
- Finding it in decoded redirect URLs (LLM might not decode)
- Finding it in link text (LLM might miss)
- Case-insensitive matching

### 4. UTM Parameter Detection

```python
# Lines 264-273: Regex finds UTM parameters
raw_links_lower = [str(a.get("href", "")).lower() for a in links]
decoded_lower = [d.lower() for _, d in decoded_pairs]
any_utm_present = any(
    any(k in url for k in ["utm_source", "utm_medium", "utm_campaign"]) 
    for url in (raw_links_lower + decoded_lower)
)

# Post-processing (Lines 365-370): Override LLM with regex results
if any_utm_present:
    result["no_utm"] = False
    result["no_required_utm"] = not full_trio_present
else:
    result["no_utm"] = True
    result["no_required_utm"] = False
```

**What it processes**:
- Raw URLs: `"https://example.com?utm_source=email"`
- Decoded redirect URLs: `"https://example.com?utm_source=email&utm_medium=email"`
- Checks for all three: `utm_source`, `utm_medium`, `utm_campaign`

**Why override?** UTM detection is **purely pattern-based** (URL parsing). Regex is:
- More reliable for URL parsing
- Can check decoded redirect URLs (LLM might not decode)
- Deterministic (either present or not)

---

## The Complete Flow

```
┌─────────────────────────────────────────────────────────┐
│ STEP 1: Regex Preprocessing (BEFORE LLM)               │
├─────────────────────────────────────────────────────────┤
│ Runs regex patterns on:                                 │
│ • Phone numbers (pattern matching)                      │
│ • Offers (price/percentage patterns)                    │
│ • Unsubscribe (text search)                             │
│ • UTM parameters (URL parsing)                          │
│                                                          │
│ Results stored in variables:                            │
│ • has_phone_text = True/False                          │
│ • has_offer_strong_cues = True/False                    │
│ • has_unsub_text = True/False                           │
│ • any_utm_present = True/False                          │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 2: LLM Detection                                   │
├─────────────────────────────────────────────────────────┤
│ Sends HTML to Claude                                    │
│                                                          │
│ Claude analyzes:                                        │
│ • HTML structure                                        │
│ • Content context                                       │
│ • Semantic meaning                                      │
│                                                          │
│ Returns JSON with 9 booleans:                           │
│ {                                                       │
│   "no_phone_number": true,   ← LLM says "missing"       │
│   "no_offer": true,           ← LLM says "missing"      │
│   "no_unsub_link": true,      ← LLM says "missing"      │
│   ...                                                      │
│ }                                                       │
└─────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────┐
│ STEP 3: Post-Processing (Override LLM)                 │
├─────────────────────────────────────────────────────────┤
│ Check regex results:                                    │
│                                                          │
│ if has_phone_text:                                      │
│   result["no_phone_number"] = False  ← Override!        │
│   # LLM said "missing" but regex found it               │
│                                                          │
│ if has_offer_strong_cues:                               │
│   result["no_offer"] = False  ← Override!                │
│   # LLM said "missing" but regex found it               │
│                                                          │
│ if has_unsub_text:                                      │
│   result["no_unsub_link"] = False  ← Override!          │
│   # LLM said "missing" but regex found it               │
│                                                          │
│ if any_utm_present:                                     │
│   result["no_utm"] = False  ← Override!                  │
│   # Use regex result (more reliable for URLs)            │
└─────────────────────────────────────────────────────────┘
                          ↓
                    Final Result
```

---

## Why This Approach?

### 1. LLM Strengths vs Weaknesses

**LLM is Good At:**
- ✅ Understanding context ("3 months free" = offer)
- ✅ Detecting missing personalization (no name)
- ✅ Identifying broken links (semantic analysis)
- ✅ Understanding email structure

**LLM Can Miss:**
- ❌ Structured data (phone numbers in specific formats)
- ❌ Hidden data (UTM in decoded redirect URLs)
- ❌ Pattern matching (exact text matches)
- ❌ Data in alt text or link text (might not focus on)

### 2. Regex Strengths

**Regex is Good At:**
- ✅ Pattern matching (phone numbers, prices, percentages)
- ✅ URL parsing (UTM parameters)
- ✅ Text search (unsubscribe)
- ✅ Deterministic (if pattern matches, it's there)

**Regex is Weak At:**
- ❌ Context understanding ("save money" vs actual offer)
- ❌ Semantic analysis (broken links)
- ❌ Understanding structure

### 3. The Hybrid Solution

**Best of Both Worlds:**
- LLM provides **contextual understanding**
- Regex provides **reliable pattern matching**
- Post-processing **combines both**:
  - Use LLM for complex analysis
  - Override with regex when regex finds definitive evidence

---

## Real Example

### Scenario: Email with phone number in alt text

**Email HTML:**
```html
<img src="banner.jpg" alt="Call us at (888) 555-0123">
<p>Contact us for more information.</p>
```

### LLM Analysis:
```json
{
  "no_phone_number": true  // ← LLM says "missing" (didn't check alt text carefully)
}
```

### Regex Analysis:
```python
alt_texts_lower = "call us at (888) 555-0123"
has_phone_text = bool(re.search(PHONE_PATTERN, alt_texts_lower))
# Returns: True  ← Regex found it!
```

### Post-Processing:
```python
if has_phone_text:  # True
    result["no_phone_number"] = False  # Override LLM!
```

### Final Result:
```json
{
  "no_phone_number": false  // ← Correct! Phone is present (in alt text)
}
```

**Why this matters:** Phone numbers in alt text are still valid phone numbers. Regex catches what LLM might miss.

---

## What Gets Overridden

### Always Overridden (Regex > LLM):

1. **Phone Numbers** (Lines 356-357)
   - If regex finds phone pattern → Override LLM
   - If `tel:` link found → Override LLM

2. **Unsubscribe** (Lines 359-360)
   - If regex finds "unsubscribe" text → Override LLM
   - If found in decoded URLs → Override LLM

3. **UTM Parameters** (Lines 365-370)
   - Always use regex result (more reliable for URL parsing)

### Conditionally Overridden:

4. **Offers** (Lines 362-363)
   - Only if **strong** offer cues found (prices, percentages)
   - Weak cues (keywords) don't override

### Never Overridden (LLM Only):

- `no_subject` - LLM analyzes subject line
- `no_first_name` - LLM understands personalization context
- `has_broken_links` - LLM analyzes link validity semantically
- `has_base64_redirect` - LLM detects encoding patterns

---

## Performance Considerations

### Why Run Regex Before LLM?

```python
# Regex runs BEFORE LLM (lines 241-276)
has_phone_text = bool(re.search(PHONE_PATTERN, text))  # Fast (local)

# Then LLM call (lines 295-297)
response = bedrock_client.invoke_model(...)  # Slow (API call)

# Then use regex results for post-processing (lines 356-370)
if has_phone_text:
    result["no_phone_number"] = False
```

**Benefits:**
1. **Speed**: Regex runs locally (milliseconds) vs LLM API call (seconds)
2. **Efficiency**: Get regex results while waiting for LLM
3. **Cost**: No extra API calls needed

---

## Summary

### Question: Why use regex after LLM?

**Answer**: To **override LLM mistakes** when regex finds definitive evidence.

### What Regex Processes:

1. **Phone Numbers**: Pattern matching in text, alt text, link text, `tel:` links
2. **Offers**: Strong patterns (prices, percentages, "free X months")
3. **Unsubscribe**: Text search in body, links, decoded URLs
4. **UTM Parameters**: URL parsing (raw and decoded)

### Why This Works:

- **LLM**: Great for context, but can miss structured data
- **Regex**: Great for patterns, but can't understand context
- **Hybrid**: Use LLM for complex analysis, override with regex for reliability

### The Result:

- More accurate than LLM alone
- More reliable than regex alone
- Best of both worlds: AI understanding + deterministic pattern matching

---

## Key Insight

**The LLM doesn't just return booleans - it returns intelligent analysis.**

But for **structured data** (phone numbers, URLs, exact text), **regex is more reliable**.

So the system:
1. Gets LLM's intelligent analysis
2. Validates with regex for structured data
3. Overrides LLM when regex finds definitive evidence

This ensures **accuracy** while maintaining **contextual understanding**.

