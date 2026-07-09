# Detailed Explanation: Steps 4 & 5 - LLM Processing Flow

## Overview

This document explains exactly how emails are processed before and during LLM analysis, answering:
- Is HTML parsed by libraries first or sent raw to LLM?
- What information is extracted before sending to LLM?
- What exactly does the LLM receive?
- How are results combined?

---

## Step 4: Single Email Processing (`process_single_email`)

### Location: Lines 586-647

### What Happens:

```python
def process_single_email(key: str, bucket_name: str):
    # 1. FETCH EMAIL FROM S3
    eml_content_bytes = fetch_file(bucket_name, key)
    # Returns: Raw bytes of .eml file
    
    # 2. PARSE EMAIL HEADERS (using Python's email library)
    headers = parse_eml_content(eml_content_bytes)
    # Returns: {"from": "...", "to": "...", "subject": "...", "date": "..."}
    # Uses: email.message_from_bytes() - standard Python library
    
    # 3. EXTRACT HTML CONTENT (using Python's email library)
    html_content = extract_html_content(eml_content_bytes)
    # Returns: HTML as a STRING (raw HTML text)
    # Uses: email.message_from_bytes() + walks through MIME parts
    # This extracts the HTML body from the multipart email
    
    # 4. CALL AI DETECTION
    genai_result = detect_issues_with_genai(
        html_content,      # Raw HTML string
        headers.get("subject", ""),  # Subject line
        headers.get("to", "")        # Recipient email
    )
```

### Key Points:

1. **Email Parsing**: Uses Python's built-in `email` library to:
   - Parse email headers (from, to, subject, date)
   - Extract HTML body from multipart MIME structure
   - Handle encoding (UTF-8, etc.)

2. **HTML Extraction**: The HTML is extracted as a **raw string** - no parsing yet!

3. **What Gets Passed**: 
   - Raw HTML string (full HTML content)
   - Subject line (string)
   - To email (string)

---

## Step 5: AI Detection (`detect_issues_with_genai`)

### Location: Lines 203-478

### The Processing Flow:

```
Raw HTML String
    ↓
[LOCAL PREPROCESSING - BeautifulSoup]
    ├─→ Parse HTML structure
    ├─→ Extract all links
    ├─→ Decode base64 redirect URLs
    └─→ Extract text content for heuristics
    ↓
[LOCAL HEURISTICS - Regex]
    ├─→ Check for phone numbers
    ├─→ Check for offers
    ├─→ Check for unsubscribe
    └─→ Check for UTM parameters
    ↓
[BUILD PROMPT]
    ├─→ Include raw HTML (truncated if large)
    ├─→ Include decoded links
    ├─→ Include email metadata
    └─→ Include detection instructions
    ↓
[SEND TO CLAUDE LLM]
    ├─→ LLM receives full HTML + context
    ├─→ LLM analyzes HTML structure and content
    └─→ LLM returns JSON with issue flags
    ↓
[POST-PROCESSING]
    ├─→ Validate LLM response
    ├─→ Override with hard evidence (regex matches)
    └─→ Optional vision fallback
```

---

## Detailed Breakdown: What Happens Before LLM

### Phase 1: HTML Parsing with BeautifulSoup (Lines 209-233)

```python
# Line 210-213: Parse HTML locally using BeautifulSoup
from bs4 import BeautifulSoup

soup = BeautifulSoup(html_content, "html.parser")
# soup is now a parsed HTML tree object

links = soup.find_all("a", href=True)
# Extract all <a> tags with href attributes
```

**What This Does:**
- Parses the HTML string into a structured tree
- Extracts all anchor tags (`<a>`) with links
- Creates a navigable tree structure

**Why Do This Locally?**
- Need to extract links for decoding redirect URLs
- Need text content for regex heuristics
- Need to prepare decoded links to include in prompt

### Phase 2: Link Decoding (Lines 215-233)

```python
# Collect decoded links
decoded_pairs: list[tuple[str, str]] = []
for link in links:
    href = link.get("href", "")
    decoded = decode_redirect_url(href)  # Decode base64 redirects
    if decoded:
        decoded_pairs.append((href, decoded))

# Sort: prioritize links with UTM parameters
decoded_pairs.sort(key=_utm_priority)

# Format for prompt
decoded_links: list[str] = []
for href, decoded in decoded_pairs[:10]:  # Top 10 only
    decoded_links.append(f"Original: {href[:100]}...")
    decoded_links.append(f"Decoded: {decoded[:100]}...")
```

**What This Does:**
- Finds links with base64-encoded redirect parameters (e.g., `?e=base64string`)
- Decodes them to reveal actual destination URLs
- Prioritizes links with UTM parameters
- Formats them for inclusion in the prompt

**Example:**
```
Original: https://track.example.com?e=cDE9Q0FNUEFJR05fTkFNRSZwMj1TT1VSQ0VfTkFNRQ=
Decoded: https://www.example.com?utm_source=email&utm_medium=email
```

### Phase 3: Text Extraction for Heuristics (Lines 241-276)

```python
# Extract text content
text_body_lower = soup.get_text().lower()
# Gets all visible text from HTML (strips HTML tags)

# Extract alt text from images
alt_texts_lower = " ".join([
    (img.get("alt") or "").lower() 
    for img in soup.find_all("img")
])

# Extract link text
link_texts_lower = " ".join([
    (a.get_text() or "").lower() 
    for a in links
])

# Combine all text sources
combined_offer_text = " ".join([
    text_body_lower, 
    alt_texts_lower, 
    link_texts_lower
])
```

**What This Does:**
- Extracts all visible text from HTML (removes tags)
- Extracts alt text from images
- Extracts clickable link text
- Combines them for comprehensive text search

**Why?** To run regex patterns on the text before sending to LLM.

### Phase 4: Regex Heuristics (Lines 242-276)

```python
# Check for offers
has_offer_weak_cues = any(k in text_body_lower for k in OFFER_WEAK_KEYWORDS)
has_offer_strong_cues = any(
    re.search(rx, combined_offer_text) 
    for rx in OFFER_STRONG_PATTERNS
)
# Patterns like: r"\$\d+", r"\b\d{1,3}%\b", r"\bfree\s+\d+\s+months\b"

# Check for phone numbers
has_phone_text = bool(re.search(
    PHONE_PATTERN_IMPROVED, 
    combined_phone_text
))
# Pattern: r"(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"

# Check for unsubscribe
has_unsub_text = bool(re.search(
    UNSUB_PATTERN, 
    combined_unsub_text, 
    re.IGNORECASE
))
# Pattern: r"\bunsubscribe\b"

# Check for tel: links
has_tel_link = any(
    str(a.get("href", "")).lower().startswith("tel:") 
    for a in links
)

# Check for UTM parameters
any_utm_present = any(
    any(k in url for k in ["utm_source", "utm_medium", "utm_campaign"]) 
    for url in (raw_links_lower + decoded_lower)
)
```

**What This Does:**
- Runs regex patterns to find phone numbers, offers, unsubscribe text
- Checks for `tel:` links
- Checks for UTM parameters in URLs (raw and decoded)
- Creates "text_findings" dictionary with preliminary results

**Why Before LLM?**
- Provides "hard evidence" that can override LLM results
- Faster than waiting for LLM response
- More reliable for pattern matching (regex is deterministic)

---

## What Gets Sent to the LLM

### The Prompt Structure (Lines 108-200)

The `create_detection_prompt()` function builds what Claude receives:

```python
prompt = f"""
You are an expert email quality analyst. Analyze the following email content and detect specific issues.

EMAIL METADATA:
- Subject: {subject}
- To: {to_email}

EMAIL HTML CONTENT:
{html_preview}  # ← RAW HTML (truncated if > 17,000 chars)

{decoded_links_text}  # ← Decoded redirect URLs (if any)

DETECTION TASK:
Analyze this email and detect the following 9 specific issues...

[Detailed instructions for each issue...]

OUTPUT FORMAT:
Return exactly one minified JSON object:
{{
    "no_subject": boolean,
    "no_first_name": boolean,
    ...
}}
"""
```

### What Claude Receives:

1. **Raw HTML Content** (the actual HTML string)
   - If > 17,000 chars: First 12,000 + last 5,000 (keeps header/footer)
   - Includes all HTML tags, attributes, structure
   - Claude parses and understands the HTML structure

2. **Email Metadata**
   - Subject line
   - Recipient email address

3. **Decoded Redirect Links** (if any)
   - Original encoded URL
   - Decoded destination URL
   - Helps Claude find UTM parameters hidden in redirects

4. **Detailed Instructions**
   - Definition of each of the 9 issues
   - Rules for detection
   - Examples of what to look for

### Example of What Claude Sees:

```
EMAIL HTML CONTENT:
<html>
  <head><title>Welcome</title></head>
  <body>
    <h1>Welcome John!</h1>
    <p>Get 3 months free!</p>
    <a href="https://example.com?utm_source=email">Click here</a>
    <img src="banner.jpg" alt="Special Offer">
    <a href="tel:+18885550123">Call us</a>
    <a href="unsubscribe">Unsubscribe</a>
  </body>
</html>

DECODED REDIRECT LINKS:
Original: https://track.example.com?e=aHR0cHM6Ly...
Decoded: https://www.example.com?utm_source=email&utm_medium=email
---
```

**Key Point**: Claude receives the **RAW HTML** and parses it itself. We don't send pre-parsed/extracted data - Claude analyzes the full HTML structure.

---

## How the LLM Processes the HTML

### What Claude Does:

1. **Parses HTML Structure**
   - Understands the DOM structure
   - Identifies semantic elements (headers, links, images, etc.)
   - Recognizes email-specific patterns

2. **Analyzes Content**
   - Reads visible text
   - Checks alt text on images
   - Examines link text and destinations
   - Looks for patterns (phone numbers, offers, etc.)

3. **Contextual Understanding**
   - Understands context (e.g., "3 months free" = offer)
   - Distinguishes generic copy from actual offers
   - Recognizes personalization patterns
   - Identifies missing required elements

4. **Returns Structured JSON**
   ```json
   {
     "no_subject": false,
     "no_first_name": false,
     "no_offer": false,
     "no_phone_number": false,
     "no_unsub_link": false,
     "has_broken_links": false,
     "no_utm": false,
     "no_required_utm": false,
     "has_base64_redirect": true
   }
   ```

---

## Post-Processing: Combining LLM + Heuristics

### After LLM Response (Lines 354-370)

```python
# Post-processing overrides using hard evidence

# Phone: If regex found phone → override LLM
if has_phone_text or has_tel_link:
    result["no_phone_number"] = False  # Override LLM if it said True

# Unsubscribe: If regex found unsubscribe → override LLM
if has_unsub_text or has_unsub_link_text or has_unsub_in_decoded:
    result["no_unsub_link"] = False  # Override LLM if it said True

# Offer: If strong offer cues found → override LLM
if has_offer_strong_cues:
    result["no_offer"] = False  # Override LLM if it said True

# UTM: Use regex results (more reliable than LLM for this)
if any_utm_present:
    result["no_utm"] = False
    result["no_required_utm"] = not full_trio_present
else:
    result["no_utm"] = True
    result["no_required_utm"] = False
```

### Why Post-Processing?

1. **Reliability**: Regex is deterministic - if it finds a phone number, it's definitely there
2. **Speed**: Regex is faster than waiting for LLM
3. **Accuracy**: Pattern matching is more reliable for structured data (phone numbers, URLs)
4. **Override LLM Mistakes**: If LLM misses something regex finds, we correct it

### The Hybrid Approach:

```
┌─────────────────────────────────────┐
│  LLM Analysis (Contextual)         │
│  - Understands meaning             │
│  - Detects missing personalization │
│  - Identifies broken links         │
│  - Finds missing elements          │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  Regex Heuristics (Pattern Match)   │
│  - Phone numbers (regex)            │
│  - Offers (keywords + patterns)     │
│  - Unsubscribe (text search)        │
│  - UTM parameters (URL parsing)    │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  Post-Processing                    │
│  - Override LLM with hard evidence  │
│  - Combine best of both             │
│  - Final result                     │
└─────────────────────────────────────┘
```

---

## Optional: Vision Fallback

### When Activated (Lines 372-401)

If the email has images and text analysis might have missed information:

```python
if ENABLE_VISION_FALLBACK and should_use_vision(html_content, soup, text_findings):
    images = collect_images_for_vision(soup)
    # Collects up to 3 images (hero, CTA, banner prioritized)
    # Fetches images from allowlisted domains
    # Converts to base64
    
    # Send to Claude with images
    mm_content = [
        {"type": "text", "text": prompt},
        {"type": "input_image", "image_base64": "...", "image_format": "png"},
        ...
    ]
    
    # Claude analyzes images for text (e.g., phone numbers, offers in images)
    # Merge results (conservative OR logic)
```

**What Claude Does with Images:**
- Reads text embedded in images (OCR-like)
- Identifies offers shown in images
- Finds phone numbers in images
- Detects unsubscribe text in images

---

## Complete Data Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│ STEP 4: process_single_email()                             │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  S3 .eml File (bytes)                                       │
│       ↓                                                      │
│  parse_eml_content()                                        │
│  → Headers: {from, to, subject, date}                       │
│       ↓                                                      │
│  extract_html_content()                                     │
│  → HTML String (raw)                                        │
│       ↓                                                      │
│  detect_issues_with_genai(html, subject, to)                │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│ STEP 5: detect_issues_with_genai()                         │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  [LOCAL PREPROCESSING]                                      │
│  ┌──────────────────────────────────────────┐             │
│  │ BeautifulSoup.parse(html)                 │             │
│  │ → Extract links                           │             │
│  │ → Extract text content                    │             │
│  │ → Extract alt text                        │             │
│  └──────────────────────────────────────────┘             │
│       ↓                                                      │
│  ┌──────────────────────────────────────────┐             │
│  │ decode_redirect_url() for each link       │             │
│  │ → Decode base64 redirects                │             │
│  │ → Prioritize UTM links                   │             │
│  └──────────────────────────────────────────┘             │
│       ↓                                                      │
│  ┌──────────────────────────────────────────┐             │
│  │ Regex Heuristics                          │             │
│  │ → Phone pattern matching                  │             │
│  │ → Offer keyword/pattern matching          │             │
│  │ → Unsubscribe text search                 │             │
│  │ → UTM parameter detection                 │             │
│  └──────────────────────────────────────────┘             │
│       ↓                                                      │
│  [BUILD PROMPT]                                            │
│  ┌──────────────────────────────────────────┐             │
│  │ create_detection_prompt()                 │             │
│  │ → Include raw HTML (truncated if large)   │             │
│  │ → Include decoded links                    │             │
│  │ → Include metadata (subject, to)          │             │
│  │ → Include detection instructions          │             │
│  └──────────────────────────────────────────┘             │
│       ↓                                                      │
│  [SEND TO CLAUDE LLM]                                      │
│  ┌──────────────────────────────────────────┐             │
│  │ bedrock_client.invoke_model()              │             │
│  │ → Claude receives:                        │             │
│  │   • Raw HTML content                      │             │
│  │   • Decoded redirect links                 │             │
│  │   • Email metadata                        │             │
│  │   • Detection instructions                │             │
│  │ → Claude parses HTML itself               │             │
│  │ → Claude analyzes content                 │             │
│  │ → Claude returns JSON                     │             │
│  └──────────────────────────────────────────┘             │
│       ↓                                                      │
│  [POST-PROCESSING]                                         │
│  ┌──────────────────────────────────────────┐             │
│  │ Validate JSON response                    │             │
│  │ → Check all keys present                   │             │
│  │ → Override with regex results             │             │
│  │   • Phone: regex > LLM                    │             │
│  │   • Unsubscribe: regex > LLM              │             │
│  │   • Offer: strong patterns > LLM           │             │
│  │   • UTM: regex > LLM                      │             │
│  └──────────────────────────────────────────┘             │
│       ↓                                                      │
│  [OPTIONAL VISION FALLBACK]                                │
│  ┌──────────────────────────────────────────┐             │
│  │ If images present & text weak:             │             │
│  │ → Collect images (base64)                 │             │
│  │ → Send to Claude with images              │             │
│  │ → Claude reads text in images             │             │
│  │ → Merge results (OR logic)                │             │
│  └──────────────────────────────────────────┘             │
│       ↓                                                      │
│  Return: {success, issues, raw_response}                    │
└─────────────────────────────────────────────────────────────┘
```

---

## Key Takeaways

### 1. HTML is Parsed TWICE:

**First (Locally - BeautifulSoup):**
- Extract links for decoding
- Extract text for regex heuristics
- Prepare decoded links for prompt

**Second (By Claude LLM):**
- Claude receives RAW HTML
- Claude parses and understands HTML structure
- Claude analyzes content contextually

### 2. Hybrid Detection Strategy:

- **LLM**: Contextual understanding, semantic analysis
- **Regex**: Pattern matching, structured data detection
- **Post-Processing**: Combines best of both, overrides with hard evidence

### 3. What Gets Sent to LLM:

- ✅ Raw HTML content (full structure)
- ✅ Decoded redirect URLs (to find hidden UTMs)
- ✅ Email metadata (subject, recipient)
- ✅ Detailed detection instructions
- ❌ NOT pre-parsed/extracted data
- ❌ NOT regex results (those are used for post-processing)

### 4. Why This Approach?

- **LLM gets full context**: Can understand email structure and meaning
- **Local preprocessing**: Faster heuristics, link decoding
- **Post-processing**: Ensures accuracy by combining LLM + regex
- **Best of both worlds**: AI understanding + deterministic pattern matching

---

## Example: Complete Processing of One Email

### Input:
```html
<html>
  <body>
    <h1>Welcome!</h1>
    <p>Get 3 months free. Call us at (888) 555-0123</p>
    <a href="https://track.example.com?e=aHR0cHM6Ly...">Click here</a>
    <img src="offer.jpg" alt="Special Discount">
    <a href="unsubscribe">Unsubscribe</a>
  </body>
</html>
```

### Local Preprocessing:
1. BeautifulSoup extracts:
   - Links: `["https://track.example.com?e=...", "unsubscribe"]`
   - Text: `"Welcome! Get 3 months free. Call us at (888) 555-0123"`
   - Alt text: `"Special Discount"`

2. Decode redirect:
   - Original: `https://track.example.com?e=aHR0cHM6Ly...`
   - Decoded: `https://www.example.com?utm_source=email&utm_medium=email`

3. Regex finds:
   - Phone: ✅ `(888) 555-0123`
   - Offer: ✅ `"3 months free"`
   - Unsubscribe: ✅ `"unsubscribe"` in link
   - UTM: ✅ Found in decoded URL

### Sent to Claude:
```
EMAIL HTML CONTENT:
<html>
  <body>
    <h1>Welcome!</h1>
    <p>Get 3 months free. Call us at (888) 555-0123</p>
    <a href="https://track.example.com?e=...">Click here</a>
    <img src="offer.jpg" alt="Special Discount">
    <a href="unsubscribe">Unsubscribe</a>
  </body>
</html>

DECODED REDIRECT LINKS:
Original: https://track.example.com?e=...
Decoded: https://www.example.com?utm_source=email&utm_medium=email
```

### Claude Analysis:
- Sees HTML structure
- Reads text content
- Identifies: offer present, phone present, unsubscribe present
- Returns JSON with issue flags

### Post-Processing:
- Regex confirms phone → Override if LLM missed it
- Regex confirms offer → Override if LLM missed it
- Regex confirms unsubscribe → Override if LLM missed it
- Regex confirms UTM → Override if LLM missed it

### Final Result:
```json
{
  "no_subject": true,        // LLM detected
  "no_first_name": true,     // LLM detected (no name in content)
  "no_offer": false,          // Regex override (found "3 months free")
  "no_phone_number": false,   // Regex override (found phone)
  "no_unsub_link": false,     // Regex override (found unsubscribe)
  "has_broken_links": false,  // LLM detected
  "no_utm": false,            // Regex override (found in decoded URL)
  "no_required_utm": true,    // Regex detected (missing utm_campaign)
  "has_base64_redirect": true // LLM detected
}
```

---

## Summary

**Question**: Is HTML parsed by libraries first or sent raw to LLM?

**Answer**: **BOTH!**

1. **Local Parsing (BeautifulSoup)**: 
   - Extracts links, text, alt text
   - Decodes redirect URLs
   - Runs regex heuristics
   - Prepares decoded links for prompt

2. **LLM Parsing (Claude)**:
   - Receives RAW HTML string
   - Parses HTML structure itself
   - Analyzes content contextually
   - Returns structured JSON

3. **Post-Processing**:
   - Combines LLM results with regex results
   - Overrides LLM with hard evidence (regex)
   - Final result = best of both worlds

The system uses a **hybrid approach**: local preprocessing for speed and reliability, LLM for contextual understanding, and post-processing to combine the best of both.

