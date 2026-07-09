"""Shared configuration constants for the email QA scripts."""

from pathlib import Path

# AWS Bedrock configuration
BEDROCK_REGION = "us-east-1"
BEDROCK_MODEL_ID = "us.anthropic.claude-sonnet-4-20250514-v1:0"

# S3 configuration
BUCKET_NAME = "email-qa-data"
PREFIX = "emails_10k/test_set/"

# Common directories
DATA_DIR = Path(__file__).parent.parent / "data"
RESULTS_DIR = Path(__file__).parent.parent / "results"
VISUALIZATIONS_DIR = Path(__file__).parent.parent / "visualizations"

# Offer detection constants
OFFER_WEAK_KEYWORDS = [
    "discount",
    "promo code",
    "free trial",
    "per month",
    "limited time",
    "save ",
]

OFFER_STRONG_PATTERNS = [
    r"\b\d{1,3}%\b",  # percentage like 25%
    r"\$\d+(?:\.\d{2})?",  # price like $9 or $9.99
    r"\bfree\s+\d+\s+(?:month|months|day|days|week|weeks)\b",
    r"\b\d+\s+(?:month|months)\s+free\b",
    r"\bper\s+month\b",
    r"\bpromo\s+code\b",
    r"\boffer\s+ends\b|\bends\s+\w+\b",
]
