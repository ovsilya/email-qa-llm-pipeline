#!/usr/bin/env python3
"""
Quick token count check for SageMaker notebook.
Counts tokens in the prompt template and estimates total with email content.
"""

try:
    import tiktoken
    TIKTOKEN_AVAILABLE = True
except ImportError:
    TIKTOKEN_AVAILABLE = False
    print("WARNING: tiktoken not installed. Using rough estimate (chars/4).")
    print("Install with: pip install tiktoken")

def count_tokens(text: str) -> int:
    """Count tokens using tiktoken (cl100k_base encoding for Claude)."""
    if TIKTOKEN_AVAILABLE:
        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    else:
        # Rough estimate: ~4 characters per token
        return len(text) // 4

# Read prompt template
prompt_file = "detection_prompt_v5.txt"
try:
    with open(prompt_file, 'r', encoding='utf-8') as f:
        template = f.read()
except FileNotFoundError:
    print(f"ERROR: {prompt_file} not found in current directory")
    exit(1)

# Count template tokens (without email content)
template_clean = template.replace("{subject}", "").replace("{to_email}", "").replace("{email_content}", "")
template_tokens = count_tokens(template_clean)

print("=" * 80)
print("PROMPT TOKEN ANALYSIS")
print("=" * 80)
print(f"Prompt template file: {prompt_file}")
print(f"Template tokens (without email): {template_tokens:,}")
print(f"Template size: {len(template_clean):,} characters")
print()

# Estimate for different email sizes
print("Estimated total tokens (template + email content):")
print("-" * 80)
email_sizes = [
    (10_000, "Small (~10KB)"),
    (50_000, "Medium (~50KB)"),
    (100_000, "Large (~100KB)"),
    (200_000, "Very Large (~200KB)"),
    (500_000, "Huge (~500KB)"),
]

for email_size, description in email_sizes:
    email_tokens = email_size // 4  # Rough estimate
    total_tokens = template_tokens + email_tokens
    status = "✓ OK"
    if total_tokens > 200_000:
        status = "⚠️  EXCEEDS Claude 4.2 limit (200K)"
    if total_tokens > 1_000_000:
        status = "❌ EXCEEDS Claude 3.7 limit (1M)"
    
    print(f"  {description:20s} Email: ~{email_tokens:>7,} tokens | Total: ~{total_tokens:>7,} tokens {status}")

print()
print("Model Limits:")
print("  Claude 3.7 Sonnet: 1,000,000 input tokens (1M)")
print("  Claude 4.2 Sonnet: 200,000 input tokens (200K)")
print()
print("Recommendations:")
if template_tokens > 15_000:
    print(f"  ⚠️  Template is large ({template_tokens:,} tokens). Consider shortening.")
else:
    print(f"  ✓ Template size is reasonable ({template_tokens:,} tokens)")

print("  💡 If emails are large (>100KB), consider truncating email content")
print("  💡 Current code passes full email content - no truncation")
print("=" * 80)

