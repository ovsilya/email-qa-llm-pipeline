#!/usr/bin/env python3
"""
Count tokens in the detection prompt to check if it's too long.
Uses tiktoken to count tokens (Claude uses cl100k_base encoding).
"""

import sys
from pathlib import Path

try:
    import tiktoken
except ImportError:
    print("ERROR: tiktoken not installed. Install with: pip install tiktoken")
    sys.exit(1)

# Add parent directory to path
script_dir = Path(__file__).parent
project_dir = script_dir.parent
sys.path.insert(0, str(script_dir))
sys.path.insert(0, str(project_dir))

# Import after path setup
from prompt_utils import create_detection_prompt
from email_qa_system import OUTPUT_DIR

def count_tokens(text: str, model: str = "claude-3-7-sonnet-20250219") -> int:
    """Count tokens in text using tiktoken.
    
    Claude models use cl100k_base encoding (same as GPT-4).
    """
    try:
        # Claude uses cl100k_base encoding
        encoding = tiktoken.get_encoding("cl100k_base")
        return len(encoding.encode(text))
    except Exception as e:
        print(f"Error counting tokens: {e}")
        return 0

def estimate_tokens_rough(text: str) -> int:
    """Rough token estimate: ~4 characters per token for English text."""
    return len(text) // 4

def main():
    # Test with a sample email
    sample_eml = """From: ExampleCo <no-reply@e.example.com>
Date: Tue, 23 Sep 2025 09:34:30 -0400
Subject: Test Email
To: test@example.com
Content-Type: text/html; charset=utf-8

<!DOCTYPE html>
<html>
<head><title>Test</title></head>
<body>
<h1>Test Email</h1>
<p>This is a test email with some content.</p>
<a href="https://example.com">Link</a>
</body>
</html>
"""
    
    prompt_file = Path(__file__).parent / "detection_prompt_v5.txt"
    
    if not prompt_file.exists():
        print(f"ERROR: Prompt file not found: {prompt_file}")
        sys.exit(1)
    
    print("=" * 80)
    print("PROMPT TOKEN COUNT ANALYSIS")
    print("=" * 80)
    print(f"Prompt file: {prompt_file}")
    print()
    
    # 1. Count tokens in prompt template (without email content)
    with open(prompt_file, 'r', encoding='utf-8') as f:
        template = f.read()
    
    # Replace placeholders with empty strings to get base template size
    template_without_email = template.replace("{subject}", "").replace("{to_email}", "").replace("{email_content}", "")
    
    template_tokens = count_tokens(template_without_email)
    template_rough = estimate_tokens_rough(template_without_email)
    
    print(f"1. Prompt Template (without email content):")
    print(f"   Tokens (tiktoken): {template_tokens:,}")
    print(f"   Rough estimate: {template_rough:,} tokens (~{len(template_without_email):,} chars)")
    print()
    
    # 2. Count tokens in sample email
    sample_tokens = count_tokens(sample_eml)
    sample_rough = estimate_tokens_rough(sample_eml)
    
    print(f"2. Sample Email Content:")
    print(f"   Tokens (tiktoken): {sample_tokens:,}")
    print(f"   Rough estimate: {sample_rough:,} tokens (~{len(sample_eml):,} chars)")
    print()
    
    # 3. Count tokens in full prompt (template + sample email)
    full_prompt = create_detection_prompt(
        sample_eml,
        "Test Email",
        "test@example.com",
        prompt_file,
        OUTPUT_DIR
    )
    
    full_tokens = count_tokens(full_prompt)
    full_rough = estimate_tokens_rough(full_prompt)
    
    print(f"3. Full Prompt (template + sample email):")
    print(f"   Tokens (tiktoken): {full_tokens:,}")
    print(f"   Rough estimate: {full_rough:,} tokens (~{len(full_prompt):,} chars)")
    print()
    
    # 4. Check against model limits
    print("4. Model Token Limits:")
    print("   Claude 3.7 Sonnet: 1,000,000 input tokens (1M)")
    print("   Claude 4.2 Sonnet: 200,000 input tokens (200K)")
    print()
    
    # 5. Estimate for larger emails
    print("5. Token Estimates for Different Email Sizes:")
    email_sizes = [
        (10_000, "Small email (~10KB)"),
        (50_000, "Medium email (~50KB)"),
        (100_000, "Large email (~100KB)"),
        (200_000, "Very large email (~200KB)"),
    ]
    
    for email_size, description in email_sizes:
        # Rough estimate: template tokens + email tokens
        estimated_email_tokens = email_size // 4  # ~4 chars per token
        total_estimated = template_tokens + estimated_email_tokens
        print(f"   {description}:")
        print(f"     Estimated total: ~{total_estimated:,} tokens")
        if total_estimated > 200_000:
            print(f"     ⚠️  WARNING: Exceeds Claude 4.2 limit (200K)")
        if total_estimated > 1_000_000:
            print(f"     ⚠️  WARNING: Exceeds Claude 3.7 limit (1M)")
        print()
    
    # 6. Recommendations
    print("6. Recommendations:")
    if template_tokens > 10_000:
        print(f"   ⚠️  Template is large ({template_tokens:,} tokens). Consider shortening.")
    else:
        print(f"   ✓ Template size is reasonable ({template_tokens:,} tokens)")
    
    if full_tokens > 50_000:
        print(f"   ⚠️  Even with small email, prompt is large ({full_tokens:,} tokens)")
        print(f"   ⚠️  Large emails may exceed token limits")
        print(f"   💡 Consider truncating email content if > 100KB")
    else:
        print(f"   ✓ Sample prompt size is reasonable ({full_tokens:,} tokens)")
    
    print("=" * 80)

if __name__ == "__main__":
    main()

