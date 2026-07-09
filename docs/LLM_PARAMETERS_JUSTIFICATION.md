# LLM Parameters Justification for HTML Parsing & QA Analysis

## Updated Parameters

```python
request_body = {
    "anthropic_version": "bedrock-2023-05-31",
    "max_tokens": 1000,
    "temperature": 0.0,           # Minimum for deterministic output
    "top_p": 0.9,                 # Focused sampling
    "thinking_budget": 1024,      # Reasoning tokens
    "messages": [{"role": "user", "content": prompt}],
}
```

---

## Parameter Selection & Justification

### 1. **`temperature: 0.0`** (Minimum)

**Selection**: Minimum temperature (0.0)

**Justification**:
- **QA Analysis Requirement**: Email QA is a deterministic task - the same email should always produce the same results
- **Consistency**: Critical for fair comparison with baseline regex detection
- **Reproducibility**: Essential for debugging and validation
- **Structured Output**: JSON boolean values don't need creativity - they need accuracy
- **HTML Parsing**: Parsing HTML is a structured task, not creative writing

**Trade-off**: 
- ✅ Maximum consistency and reproducibility
- ✅ Best for structured, factual tasks
- ⚠️ Slightly less "natural" language (not needed for JSON output)

---

### 2. **`thinking_budget: 1024`** (1024 tokens)

**Selection**: 1024 thinking tokens

**Justification**:
- **Complex HTML Parsing**: HTML can have nested structures, hidden elements, encoded URLs
- **Multi-step Reasoning**: Model needs to:
  1. Parse HTML structure
  2. Find all links
  3. Decode base64 URLs
  4. Check multiple locations (text, alt, links, images)
  5. Validate UTM parameters
  6. Make 9 independent boolean decisions
- **Cost Efficiency**: Thinking tokens are typically cheaper than output tokens
- **Quality Improvement**: Allows model to "think through" complex cases before answering
- **HTML Complexity**: Emails can have 100+ links, nested divs, inline styles - requires reasoning

**Why 1024?**:
- Sufficient for reasoning about HTML structure and multiple checks
- Not excessive (keeps costs reasonable)
- Good balance for emails with moderate complexity (10-50 links)

**Use Cases Where Thinking Helps**:
- Deciding if a base64-encoded URL contains UTM parameters
- Determining if "unsubscribe" text in an image counts
- Parsing complex nested HTML structures
- Handling edge cases in phone number formats

---

### 3. **`top_p: 0.9`** (Nucleus Sampling)

**Selection**: 0.9 (focused sampling)

**Justification**:
- **Structured Output**: We need consistent JSON, not creative variations
- **Balance**: 0.9 provides focus while allowing slight flexibility for edge cases
- **Lower than Default**: Default is often 0.95-1.0, but we want more determinism
- **HTML Parsing**: Parsing is a structured task - we want the model to focus on the most likely correct interpretation

**Why Not Lower?**:
- 0.7-0.8 might be too restrictive and miss valid interpretations
- 0.9 allows handling of ambiguous cases while maintaining consistency

**Why Not Higher?**:
- 0.95-1.0 (default) allows too much variation for QA tasks
- We want focused, consistent results

---

### 4. **`max_tokens: 1000`** (Unchanged)

**Selection**: Keep at 1000

**Justification**:
- **Output Size**: JSON with 9 boolean values ≈ 200-300 tokens
- **Headroom**: 1000 provides 3-5x headroom for edge cases
- **Cost**: Reasonable limit that prevents runaway generation
- **Sufficient**: No need to increase - JSON responses are compact

---

### 5. **Parameters NOT Set**

**`top_k`**: Not set
- **Reason**: `top_p` is sufficient for controlling sampling
- **Claude models**: Typically use `top_p` (nucleus sampling) rather than `top_k`

**`system` message**: Not set
- **Reason**: Instructions are already in the prompt template
- **Alternative**: Could add system message for consistency, but current approach works

**`stop_sequences`**: Not set
- **Reason**: Not needed - JSON extraction handles response parsing
- **Current approach**: Extract JSON from response text (more flexible)

---

## Task-Specific Rationale

### HTML Parsing Requirements

**Why These Parameters Help**:

1. **`temperature: 0.0`**:
   - HTML structure is deterministic - same HTML should parse the same way
   - Link extraction should be consistent
   - URL decoding should be reproducible

2. **`thinking_budget: 1024`**:
   - Allows model to reason through:
     - Complex nested HTML structures
     - Multiple link locations to check
     - Base64 decoding logic
     - Pattern matching for phone numbers, UTM, unsubscribe
   - Helps with edge cases (e.g., "unsubscribe" in image vs. text)

3. **`top_p: 0.9`**:
   - Focuses on most likely correct HTML interpretation
   - Reduces false positives from ambiguous parsing
   - Maintains consistency in link detection

### QA Analysis Requirements

**Why These Parameters Help**:

1. **`temperature: 0.0`**:
   - QA is pass/fail - needs deterministic results
   - Same email should always get same issue flags
   - Critical for comparison with baseline detection

2. **`thinking_budget: 1024`**:
   - Allows model to consider all 9 issues systematically
   - Helps with complex cases (e.g., "is this really an offer or just marketing copy?")
   - Enables cross-checking (e.g., UTM in decoded URL vs. raw URL)

3. **`top_p: 0.9`**:
   - Focuses on most accurate issue detection
   - Reduces false positives/negatives
   - Maintains consistency across similar emails

---

## Expected Impact

### Positive Effects:
- ✅ **More Consistent Results**: Temperature 0.0 ensures reproducibility
- ✅ **Better Complex Case Handling**: Thinking budget helps with difficult HTML parsing
- ✅ **Improved Accuracy**: Focused sampling reduces ambiguous interpretations
- ✅ **Cost Efficiency**: Thinking tokens are typically cheaper than output tokens

### Potential Considerations:
- ⚠️ **Slightly Slower**: Thinking budget adds reasoning time (but improves quality)
- ⚠️ **Slightly Higher Cost**: Thinking tokens add to token count (but improve accuracy)

---

## Comparison: Before vs. After

### Before:
```python
{
    "max_tokens": 1000,
    # No temperature (default ~1.0)
    # No top_p (default ~0.95)
    # No thinking_budget
}
```

**Issues**:
- Less deterministic (temperature default)
- No reasoning budget for complex cases
- More variation in responses

### After:
```python
{
    "max_tokens": 1000,
    "temperature": 0.0,      # Deterministic
    "top_p": 0.9,             # Focused
    "thinking_budget": 1024,  # Reasoning
}
```

**Benefits**:
- Maximum determinism for QA
- Reasoning capability for complex HTML
- Focused sampling for accuracy
- Better suited for structured tasks

---

## Validation Recommendations

After implementing these parameters, validate:

1. **Consistency Test**: Run same email multiple times - should get identical results
2. **Complex Case Test**: Test emails with:
   - Base64-encoded URLs
   - Images with text
   - Nested HTML structures
   - Edge cases (phone in image, UTM in decoded URL)
3. **Comparison Test**: Compare results with baseline detection - should see improved agreement
4. **Cost Monitoring**: Track token usage (input + thinking + output)

---

## Summary

These parameters are optimized for:
- **Deterministic QA analysis** (temperature: 0.0)
- **Complex HTML parsing** (thinking_budget: 1024)
- **Structured output** (top_p: 0.9)
- **Consistent results** (all parameters focused on reproducibility)

The combination ensures the model can reason through complex HTML structures while producing deterministic, reproducible QA results suitable for comparison with baseline detection.

