# LLM Model Configuration

## Model Information

### Model Used
- **Model ID**: `us.anthropic.claude-sonnet-4-20250514-v1:0`
- **Model Name**: Claude Sonnet 4 (Anthropic)
- **Provider**: AWS Bedrock
- **Region**: `us-east-1`

### Model Parameters (Current Configuration)

From `email_qa_system.py` lines 149-153:

```python
request_body = {
    "anthropic_version": "bedrock-2023-05-31",
    "max_tokens": 1000,
    "messages": [{"role": "user", "content": prompt}],
}
```

**Configured Parameters:**
- ✅ **`max_tokens`**: `1000` - Maximum tokens in the response
- ✅ **`anthropic_version`**: `"bedrock-2023-05-31"` - API version
- ✅ **`messages`**: Single user message with the prompt

**NOT Configured (Using Defaults):**
- ❌ **`temperature`**: Not set (uses model default, typically ~1.0)
- ❌ **`top_p`**: Not set (uses model default)
- ❌ **`top_k`**: Not set (uses model default)
- ❌ **`system`**: No system message provided
- ❌ **`thinking_budget`**: Not set (if supported by model)

---

## Token Limits

### Input Token Limits
- **Claude Sonnet 4**: Up to **200,000 input tokens** (per AWS Bedrock documentation)
- **Current Usage**: 
  - HTML content is truncated to 17,000 characters if longer (12,000 head + 5,000 tail)
  - Prompt template adds additional tokens
  - Estimated input: ~5,000-20,000 tokens per email (well within limits)

### Output Token Limits
- **Configured**: `max_tokens: 1000`
- **Actual Need**: JSON response with 9 boolean values ≈ 200-300 tokens
- **Current Setting**: 1000 tokens provides ample headroom

### Total Token Budget
- **Input**: ~5,000-20,000 tokens (varies by email size)
- **Output**: Up to 1,000 tokens (configured)
- **Total**: ~6,000-21,000 tokens per request (well within model limits)

---

## Thinking Budget

### Current Status
- **NOT Configured**: No thinking budget parameter is set
- **Model Support**: Claude Sonnet 4 may support thinking budget, but it's not enabled in this code

### What is Thinking Budget?
Thinking budget controls how many tokens the model can use for internal reasoning before generating the final answer. This is useful for:
- Complex reasoning tasks
- Cost control (thinking tokens may be cheaper)
- Latency control

### How to Enable (If Needed)
If Claude Sonnet 4 supports thinking budget, you could add it to the request:

```python
request_body = {
    "anthropic_version": "bedrock-2023-05-31",
    "max_tokens": 1000,
    "thinking_budget": 1000,  # Optional: tokens for reasoning
    "messages": [{"role": "user", "content": prompt}],
}
```

**Note**: Check AWS Bedrock documentation for Claude Sonnet 4 to confirm if this parameter is supported.

---

## Model Capabilities

### Claude Sonnet 4 Features
- **Multimodal**: Supports text and images (vision fallback is implemented)
- **Long Context**: 200K token context window
- **JSON Mode**: Can return structured JSON (used in this code)
- **High Accuracy**: Strong performance on structured tasks

### Vision Fallback
The code includes optional vision fallback (lines 225-260):
- Enabled: `ENABLE_VISION_FALLBACK = True`
- Sends images alongside text if text is weak (< 400 chars) and images are present
- Uses same model with multimodal input

---

## Current Configuration Summary

| Parameter | Value | Notes |
|-----------|-------|-------|
| Model | Claude Sonnet 4 | Latest version (20250514) |
| Max Output Tokens | 1000 | Configured, sufficient for JSON response |
| Temperature | Default | Not set, uses model default |
| Top-p | Default | Not set, uses model default |
| Top-k | Default | Not set, uses model default |
| System Message | None | No system message provided |
| Thinking Budget | Not Set | Not configured |
| Input Token Limit | 200,000 | Model limit (not configured in code) |
| Vision Support | Yes | Enabled via `ENABLE_VISION_FALLBACK` |

---

## Recommendations

### Current Settings Are Appropriate For:
- ✅ Structured JSON output (9 boolean values)
- ✅ Deterministic responses (no temperature set = more consistent)
- ✅ Cost efficiency (1000 max_tokens is sufficient)

### Consider Adjusting If:
- **More Creative Responses Needed**: Add `temperature: 0.7-1.0`
- **More Deterministic**: Add `temperature: 0.0-0.3`
- **Larger JSON Responses**: Increase `max_tokens` if needed
- **Better Reasoning**: Add `thinking_budget` if model supports it
- **System Instructions**: Add `system` message for consistent behavior

### Example Enhanced Configuration:

```python
request_body = {
    "anthropic_version": "bedrock-2023-05-31",
    "max_tokens": 1000,
    "temperature": 0.0,  # More deterministic
    "system": "You are an expert email quality analyst...",  # Optional
    # "thinking_budget": 1000,  # If supported
    "messages": [{"role": "user", "content": prompt}],
}
```

---

## Code Locations

- **Model Configuration**: `scripts/config.py` line 7
- **Request Parameters**: `scripts/email_qa_system.py` lines 149-153
- **Vision Fallback**: `scripts/email_qa_system.py` lines 225-260

