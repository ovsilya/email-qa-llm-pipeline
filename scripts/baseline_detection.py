"""
Email Analysis Script

Performs EDA on email files stored in S3, including validation for common email issues
and car brand detection using comprehensive regex patterns.

Features:
- Email content analysis (HTML metrics, readability scores)
- Car brand/model detection from vehicles.csv
- Email validation (missing elements, broken links, UTM parameters, etc.)
- Data visualizations and reporting
"""

# =============================================================================
# IMPORTS AND SETUP
# =============================================================================
import argparse
import base64
import email
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from email.policy import default
from functools import lru_cache
from pathlib import Path
from typing import Optional
from urllib.parse import parse_qs, urlparse

import boto3
import matplotlib.pyplot as plt
import pandas as pd
import requests
import seaborn as sns
from bs4 import BeautifulSoup
from config import (
    BUCKET_NAME,
    DATA_DIR,
    OFFER_STRONG_PATTERNS,
    PREFIX,
    RESULTS_DIR,
    VISUALIZATIONS_DIR,
)
from tqdm import tqdm

# =============================================================================
# CONFIGURATION, CONSTANTS, AND HELPER FUNCTIONS
# =============================================================================

# Output file paths
EMAIL_ANALYSIS_CSV = RESULTS_DIR / "email_analysis_results.csv"
BASELINE_DETECTION_CSV = RESULTS_DIR / "baseline_detection_results.csv"
EMAIL_SUMMARY_MD = RESULTS_DIR / "email_summary.md"
BASELINE_SUMMARY_MD = RESULTS_DIR / "baseline_summary.md"

# Car brand aliases for better detection
MAKE_ALIASES = {
    "ford": ["ford motor", "ford motor company"],
    "chevrolet": ["chevy", "chevrolet motors"],
    "gmc": ["general motors", "gm"],
    "cadillac": ["cadillac motors", "caddy", "caddilac"],
    "buick": ["buick motors"],
    "mercedes-benz": ["mercedes", "mercedes benz", "merc"],
    "volkswagen": ["vw", "volkswagon"],
    "ram": ["dodge ram"],
    "nissan": ["nisssan"],
}

# Regex patterns
FIRST_NAME_PATTERNS = [
    r"^([A-Z][a-z]{2,15}),\s+",
    r"(?:hi|hello|dear|hey)\s+([A-Z][a-z]{2,15})(?:,|!|\.|$)",
    r"(?:\. |\n)([A-Z][a-z]{2,15}),\s+",
    r"^([a-zA-Z]+)(?:\.|@)",
    r"\b([A-Z][a-z]{2,15}),\s+(?:your|don't|please|activate|subscribe|trial)",
]

OFFER_KEYWORDS = [
    "offer details",
    "offer",
    "pay $",
    "first 12 months",
    "first year",
    "per month",
    "free trial",
    "promo code",
]

UNSUB_PATTERN = r"\bunsubscribe\b"

PHONE_PATTERN = r"1?[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}"

UTM_PATTERN = r"(?:[?&]|^)utm_[a-zA-Z_]+="
REQUIRED_UTM_PARAMS = ["utm_source", "utm_medium", "utm_campaign"]

# Issue severity weights
ISSUE_WEIGHTS = {
    # Critical Issues (Weight: 3)
    "no_unsub_link": 3,
    "has_broken_links": 3,
    # High Issues (Weight: 2)
    "no_subject": 2,
    "no_from": 2,
    "no_header": 2,
    "no_footer": 2,
    "no_phone_number": 2,
    "no_required_utm": 2,
    # Medium Issues (Weight: 1)
    "no_first_name": 1,
    "no_hero": 1,
    "no_body": 1,
    "no_view_online": 1,
    "no_offer": 1,
    "no_utm": 1,
}

# Load car data and build detection patterns
cars_df = pd.read_csv(DATA_DIR / "cars.csv")
car_makes = cars_df["car_make"].dropna().unique().tolist()
car_models = cars_df["car_model"].dropna().unique().tolist()

all_car_terms = car_makes + car_models
CAR_MAKES_MODELS_LOWER = [
    term.lower() for term in all_car_terms if term and str(term).strip()
]

# Add aliases to the car terms
for make, aliases in MAKE_ALIASES.items():
    if make in CAR_MAKES_MODELS_LOWER:
        CAR_MAKES_MODELS_LOWER.extend(aliases)

CAR_MAKES_MODELS_LOWER = sorted(list(set(CAR_MAKES_MODELS_LOWER)))

car_terms_sorted = sorted(CAR_MAKES_MODELS_LOWER, key=len, reverse=True)
CAR_PATTERN = r"\b(" + "|".join(re.escape(term) for term in car_terms_sorted) + r")\b"

# Pre-compute filtered lists for performance
CAR_MAKES_LOWER = [make.lower() for make in car_makes]
CAR_MODELS_LOWER = [model.lower() for model in car_models]
CAR_MAKES_FILTERED = [
    term for term in CAR_MAKES_MODELS_LOWER if term in CAR_MAKES_LOWER
]
CAR_MODELS_FILTERED = [
    term for term in CAR_MAKES_MODELS_LOWER if term in CAR_MODELS_LOWER
]

# Pre-compile regex patterns for better performance
CAR_PATTERN_COMPILED = re.compile(CAR_PATTERN)
print(
    f"Loaded {len(CAR_MAKES_MODELS_LOWER)} unique car terms from cars.csv (including aliases)"
)


def fuzzy_match_car_terms(
    text_word: str, car_terms: list[str], threshold: float = 0.8, is_brand: bool = True
) -> list[tuple[str, float]]:
    """Finds fuzzy matches for car terms with brand/model thresholds."""
    matches = []
    actual_threshold = 0.85 if is_brand else 0.75

    for term in car_terms:
        if len(term) < 3 or len(text_word) < 3:
            continue

        similarity = SequenceMatcher(None, text_word.lower(), term.lower()).ratio()

        if similarity >= actual_threshold:
            matches.append((term, similarity))

    return sorted(matches, key=lambda x: x[1], reverse=True)


def safe_eval_or_keep(x: str | list[str] | object) -> list[str]:
    """Parses a stringified list or returns a list-like as a list."""
    if isinstance(x, str):
        try:
            return eval(x)
        except Exception:
            return []
    return x if isinstance(x, list) else []


def calculate_weighted_severity(row: pd.Series) -> int:
    """Computes a weighted severity score from issue flags in a row."""
    total_weight = 0
    for issue_col, weight in ISSUE_WEIGHTS.items():
        if issue_col in row and row[issue_col]:
            total_weight += weight
    return total_weight


def has_name_in_text(
    text: str, patterns: list[str], max_chars: Optional[int] = None
) -> bool:
    """Checks whether any of the given name patterns match the text."""
    if not text:
        return False
    sample = text[:max_chars] if max_chars else text
    for pattern in patterns:
        if re.search(pattern, sample, re.IGNORECASE):
            return True
    return False


@lru_cache(maxsize=1000)
def is_link_reachable(url: str, timeout: int = 3) -> bool:
    """Tests whether a URL responds successfully within a timeout."""
    if not url or url.strip() == "":
        return False

    try:
        response = requests.head(url, timeout=timeout, allow_redirects=True)
        return response.status_code < 400
    except Exception:
        return False


def decode_redirect_url(link_str: str) -> str | None:
    """Decodes base64-encoded redirect parameters from a link if present."""
    try:
        parsed = urlparse(link_str)
        params = parse_qs(parsed.query)

        # Check common redirect parameter names
        for param_name in ["e", "url", "destination", "target", "link"]:
            if param_name in params:
                encoded = params[param_name][0]
                try:
                    # Try URL-safe base64 decode with padding
                    decoded = base64.urlsafe_b64decode(encoded + "==").decode(
                        "utf-8", errors="ignore"
                    )
                    return decoded
                except Exception:
                    pass
    except Exception:
        pass
    return None


s3 = boto3.client("s3")


# =============================================================================
# S3 DATA ACCESS FUNCTIONS
# =============================================================================
def list_files(
    bucket: str, prefix: str, file_extension: str = ".eml", limit: Optional[int] = None
) -> list[str]:
    """Lists up to N files with a given extension under an S3 prefix."""
    paginator = s3.get_paginator("list_objects_v2")
    file_keys = []
    total_files_checked = 0
    batch_counts = {}

    print(
        f"Scanning S3 bucket '{bucket}' with prefix '{prefix}' for {file_extension} files..."
    )

    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            total_files_checked += 1

            # Track batch distribution
            if "/Batch_" in key:
                batch = key.split("/Batch_")[1].split("/")[0]
                batch_counts[batch] = batch_counts.get(batch, 0) + 1

            if key.endswith(file_extension):
                file_keys.append(key)
                if limit is not None and len(file_keys) >= limit:
                    print(
                        f"Found {len(file_keys)} {file_extension} files after checking {total_files_checked} total files (limited to {limit})"
                    )
                    if batch_counts:
                        print("Batch distribution:", dict(sorted(batch_counts.items())))
                    return file_keys

    print(
        f"Found {len(file_keys)} {file_extension} files after checking {total_files_checked} total files"
    )
    if batch_counts:
        print("Batch distribution:", dict(sorted(batch_counts.items())))
    return file_keys


def fetch_file(bucket: str, key: str) -> bytes:
    """Fetches an S3 object body as bytes."""
    obj = s3.get_object(Bucket=bucket, Key=key)
    return obj["Body"].read()


# =============================================================================
# EMAIL PARSING FUNCTIONS
# =============================================================================
def parse_eml_content(content: bytes) -> dict[str, str | bool | None]:
    """Parses EML bytes and extracts header fields."""
    msg = email.message_from_bytes(content, policy=default)

    email_data = {
        "from": msg.get("from", None),
        "to": msg.get("to", None),
        "subject": msg.get("subject", None),
        "date": msg.get("date", None),
    }

    return email_data


# =============================================================================
# HTML ANALYSIS FUNCTIONS
# =============================================================================
def extract_html_content(eml_content_bytes: bytes) -> str | None:
    """Extracts HTML body from EML bytes if present."""
    try:
        msg = email.message_from_bytes(eml_content_bytes, policy=default)
        for part in msg.walk():
            if part.get_content_maintype() == "text" and not part.is_attachment():
                if part.get_content_subtype() == "html":
                    charset = part.get_content_charset() or "utf-8"
                    try:
                        return part.get_payload(decode=True).decode(
                            charset, errors="ignore"
                        )
                    except (UnicodeDecodeError, LookupError):
                        pass
    except Exception:
        pass
    return None


def extract_domains_from_links(links: list[str]) -> set[str]:
    """Extracts unique domains from link URLs."""
    domains = set()
    for link in links:
        try:
            parsed = urlparse(link)
            if parsed.netloc:  # if domain exists
                domains.add(parsed.netloc)
        except Exception:
            continue
    return domains


def detect_email_blocks(
    html_body: str | None, subject: str | None = None
) -> dict[str, bool]:
    """Detects presence of email blocks using content codes.
    
    Uses flexible regex patterns to handle various template numbers (T00-T99+)
    and different HTML formatting (case, spacing, etc.).
    
    Updated to handle template numbers beyond T09 (e.g., T17) that were previously
    missed by the restrictive t0[0-9] pattern.
    
    Args:
        html_body: HTML content of the email
        subject: Email subject line
        
    Returns:
        Dictionary with boolean flags for missing blocks
    """
    blocks = {
        "no_subject": False,
        "no_header": False,
        "no_hero": False,
        "no_body": False,
        "no_view_online": False,
        "no_footer": False,
    }

    # Check subject
    if not subject or not str(subject).strip():
        blocks["no_subject"] = True

    if not html_body:
        blocks["no_header"] = True
        blocks["no_hero"] = True
        blocks["no_body"] = True
        blocks["no_view_online"] = True
        blocks["no_footer"] = True
        return blocks

    html_lower = html_body.lower()

    # More flexible patterns that handle:
    # - Template numbers T00-T99 (and potentially T000+)
    # - Case variations (already handled by html_lower)
    # - Optional whitespace around dots
    # - Different content code formats
    # - Comments and whitespace variations
    
    # Header: COV.WEL.T00.F1.* (T00 is fixed for header)
    # Pattern allows for optional whitespace and case variations
    # Also handles cases where content codes appear in comments
    header_pattern = r"cov\s*\.\s*wel\s*\.\s*t00\s*\.\s*f1\s*\.\s*[a-z0-9]"
    if not re.search(header_pattern, html_lower):
        blocks["no_header"] = True

    # Hero: COV.WEL.T[0-9]{2,}.G1.*
    # Updated to match T00-T99 (and potentially T000+ if needed)
    # Changed from t0[0-9] (T00-T09 only) to t[0-9]{2,} (T00-T99+)
    # This fixes the issue where T17 and other higher template numbers were missed
    hero_pattern = r"cov\s*\.\s*wel\s*\.\s*t[0-9]{2,}\s*\.\s*g1\s*\.\s*[a-z0-9]"
    if not re.search(hero_pattern, html_lower):
        blocks["no_hero"] = True

    # Body: COV.WEL.T[0-9]{2,}.(H1|I1|J1|K1).*
    # Updated to match T00-T99+ for any template number
    # Handles multiple body section types (H1, I1, J1, K1)
    body_pattern = r"cov\s*\.\s*wel\s*\.\s*t[0-9]{2,}\s*\.\s*(h1|i1|j1|k1)\s*\.\s*[a-z0-9]"
    if not re.search(body_pattern, html_lower):
        blocks["no_body"] = True

    # View Online: COV.WEL.T[0-9]{2,}.A1.*
    # Updated to match T00-T99+ for any template number
    view_online_pattern = r"cov\s*\.\s*wel\s*\.\s*t[0-9]{2,}\s*\.\s*a1\s*\.\s*[a-z0-9]"
    if not re.search(view_online_pattern, html_lower):
        blocks["no_view_online"] = True

    # Footer: COV.WEL.T00.(W1|X1|Y1).* (T00 is fixed for footer)
    # Handles multiple footer section types (W1, X1, Y1)
    footer_pattern = r"cov\s*\.\s*wel\s*\.\s*t00\s*\.\s*(w1|x1|y1)\s*\.\s*[a-z0-9]"
    if not re.search(footer_pattern, html_lower):
        blocks["no_footer"] = True

    return blocks


def process_single_email(key: str, bucket_name: str) -> dict:
    """Processes one S3 email object and returns analysis data."""
    try:
        eml_content_bytes = fetch_file(bucket_name, key)
        email_info = parse_eml_content(eml_content_bytes)

        # Extract HTML content for analysis
        html_body = extract_html_content(eml_content_bytes)
        html_analysis = analyze_html_content(html_body)

        # Detect email blocks
        block_flags = detect_email_blocks(html_body, email_info.get("subject"))
        html_analysis.update(block_flags)

        email_info.update(html_analysis)
        email_info["file_name"] = key.split("/")[-1]
        return email_info
    except Exception as e:
        print(f"Error processing S3 key {key}: {e}")
        return None


def analyze_html_content(
    html_body: str | None,
) -> dict[str, int | bool | list[str] | set[str] | float | None]:
    """Analyzes HTML to derive metrics and issue flags."""
    analysis = {
        "html_size_chars": len(html_body) if html_body else 0,
        "num_links": 0,
        "num_images": 0,
        "all_links": [],
        "all_image_srcs": [],
        "alt_texts": [],
        "car_make_model": [],
        "unique_link_domains": [],
        "body_text": "",
        "no_first_name": False,
        "no_offer": False,
        "no_phone_number": False,
        "no_unsub_link": False,
        "has_broken_links": False,
        "no_utm": False,
        "no_required_utm": False,
        "has_base64_redirect": False,
        "num_issues": 0,
    }

    if not html_body:
        return analysis

    try:
        soup = BeautifulSoup(html_body, "lxml")
    except Exception:
        soup = BeautifulSoup(html_body, "html.parser")

    body_text = soup.get_text()
    analysis["body_text"] = body_text

    links = soup.find_all("a", href=True)
    analysis["num_links"] = len(links)
    for link in links:
        href = link["href"]
        analysis["all_links"].append(href)
    analysis["unique_link_domains"] = list(
        extract_domains_from_links(analysis["all_links"])
    )

    images = soup.find_all("img")
    analysis["num_images"] = len(images)

    for img in images:
        if "src" in img.attrs:
            analysis["all_image_srcs"].append(img["src"])
        if "alt" in img.attrs:
            analysis["alt_texts"].append(img["alt"])
        else:
            analysis["alt_texts"].append("")

    text_content = soup.get_text().lower()
    found_makes = CAR_PATTERN_COMPILED.findall(text_content)

    if len(found_makes) < 3:
        words = text_content.split()
        for word in words:
            clean_word = re.sub(r"[^\w]", "", word)

            if len(clean_word) < 3:
                continue

            if clean_word in found_makes:
                continue

            if clean_word in CAR_MAKES_MODELS_LOWER:
                found_makes.append(clean_word)
                continue

            if len(clean_word) >= 4:
                brand_matches = fuzzy_match_car_terms(
                    clean_word, CAR_MAKES_FILTERED, is_brand=True
                )
                if brand_matches:
                    best_match, similarity = brand_matches[0]
                    if similarity >= 0.85:
                        found_makes.append(best_match)
                        continue

                model_matches = fuzzy_match_car_terms(
                    clean_word, CAR_MODELS_FILTERED, is_brand=False
                )
                if model_matches:
                    best_match, similarity = model_matches[0]
                    if similarity >= 0.75:
                        found_makes.append(best_match)

    analysis["car_make_model"] = list(set(found_makes))

    # Offer detection: require strong promotional cues to reduce false positives
    text_content = soup.get_text().lower()
    alt_texts_lower = " ".join([(img.get("alt") or "").lower() for img in images])
    link_texts_lower = " ".join([(a.get_text() or "").lower() for a in links])
    combined_offer_text = " ".join([text_content, alt_texts_lower, link_texts_lower])

    has_offer_cues = any(
        re.search(rx, combined_offer_text) for rx in OFFER_STRONG_PATTERNS
    )

    issues = []

    if not has_offer_cues:
        analysis["no_offer"] = True
        issues.append("no_offer")

    # Check for phone in text content
    has_phone_text = re.search(PHONE_PATTERN, text_content)

    # Also check for tel: links (like unsubscribe detection)
    has_phone_in_links = False
    for link in links:
        href = str(link.get("href", "")).lower()
        if "tel:" in href:
            has_phone_in_links = True
            break

    has_phone = has_phone_text or has_phone_in_links
    if not has_phone:
        analysis["no_phone_number"] = True
        issues.append("no_phone_number")

    has_unsub_text = re.search(UNSUB_PATTERN, text_content, re.IGNORECASE)
    has_unsub_link = False

    for link in links:
        link_text = link.get_text().lower()
        if re.search(UNSUB_PATTERN, link_text, re.IGNORECASE):
            has_unsub_link = True
            break

    if not (has_unsub_text and has_unsub_link):
        analysis["no_unsub_link"] = True
        issues.append("no_unsub_link")

    broken_links = []
    placeholder_patterns = ["#", "javascript:void(0)", "void(0)", "javascript:;"]
    check_link_reachability = (
        False  # Set to True for deep URL verification (slow but thorough)
    )

    for link in analysis["all_links"]:
        is_broken = False

        if not link or str(link).strip() == "":
            is_broken = True
        elif any(
            placeholder in str(link).lower() for placeholder in placeholder_patterns
        ):
            is_broken = True
        elif check_link_reachability:
            is_broken = not is_link_reachable(link)

        if is_broken:
            broken_links.append(link)

    if broken_links:
        analysis["has_broken_links"] = True
        issues.append("has_broken_links")

    has_base64_redirect = False
    for link in analysis["all_links"]:
        link_str = str(link)
        decoded = decode_redirect_url(link_str)
        if decoded:
            has_base64_redirect = True
            break

    analysis["has_base64_redirect"] = has_base64_redirect

    has_utm = False
    found_utm_params = set()

    if analysis["all_links"]:
        for link in analysis["all_links"]:
            link_str = str(link).lower()
            if re.search(UTM_PATTERN, link_str):
                has_utm = True
                utm_matches = re.findall(r"utm_[a-zA-Z_]+=", link_str)
                for match in utm_matches:
                    found_utm_params.add(match.rstrip("="))

            # Also check decoded redirect URL
            decoded = decode_redirect_url(str(link))
            if decoded:
                decoded_lower = decoded.lower()
                if re.search(UTM_PATTERN, decoded_lower):
                    has_utm = True
                    utm_matches = re.findall(r"utm_[a-zA-Z_]+=", decoded_lower)
                    for match in utm_matches:
                        found_utm_params.add(match.rstrip("="))

    if not has_utm:
        analysis["no_utm"] = True
        issues.append("no_utm")

    has_required_utm = False
    if analysis["all_links"]:
        for link in analysis["all_links"]:
            link_str = str(link).lower()
            link_has_all_required = all(
                f"{param}=" in link_str for param in REQUIRED_UTM_PARAMS
            )
            if link_has_all_required:
                has_required_utm = True
                break

            # Also check decoded redirect URL
            decoded = decode_redirect_url(str(link))
            if decoded:
                decoded_lower = decoded.lower()
                link_has_all_required = all(
                    f"{param}=" in decoded_lower for param in REQUIRED_UTM_PARAMS
                )
                if link_has_all_required:
                    has_required_utm = True
                    break
    if not has_required_utm:
        analysis["no_required_utm"] = True
        issues.append("no_required_utm")

    analysis["num_issues"] = len(issues)

    return analysis


# =============================================================================
# MAIN ANALYSIS EXECUTION
# =============================================================================
def run_eda(bucket_name: str, prefix: str, limit: Optional[int] = None) -> pd.DataFrame:
    """Runs EDA over EML files from S3 and returns a results dataframe."""
    all_email_data = []
    eml_keys = list_files(bucket_name, prefix, file_extension=".eml", limit=limit)

    limit_text = f" (limited to {limit})" if limit is not None else " (no limit)"
    print(
        f"Found {len(eml_keys)} EML files under s3://{bucket_name}/{prefix}{limit_text}"
    )

    print("Processing emails...")
    all_email_data = []

    max_workers = min(4, len(eml_keys))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_key = {
            executor.submit(process_single_email, key, bucket_name): key
            for key in eml_keys
        }

        for future in tqdm(
            as_completed(future_to_key),
            total=len(eml_keys),
            desc="Processing emails",
            unit="email",
        ):
            result = future.result()
            if result is not None:
                all_email_data.append(result)

    df = pd.DataFrame(all_email_data)
    df["date"] = pd.to_datetime(df["date"], errors="coerce").fillna(pd.NaT)
    df["num_car_make_detected"] = df["car_make_model"].apply(
        lambda x: len(
            [
                car
                for car in (x if isinstance(x, list) else [])
                if car in CAR_MAKES_LOWER
            ]
        )
    )

    for idx, row in df.iterrows():
        # Recalculate num_issues to include all issues in ISSUE_WEIGHTS (including block flags)
        num_issues_count = 0
        for issue_col in ISSUE_WEIGHTS.keys():
            if issue_col in df.columns and pd.notna(row[issue_col]) and row[issue_col]:
                num_issues_count += 1
        df.at[idx, "num_issues"] = num_issues_count

        subject = str(row["subject"])
        to_email = str(row["to"])
        body_text = str(row["body_text"]) if pd.notna(row["body_text"]) else ""

        has_first_name = (
            has_name_in_text(subject, FIRST_NAME_PATTERNS)
            or has_name_in_text(to_email, FIRST_NAME_PATTERNS)
            or has_name_in_text(body_text, FIRST_NAME_PATTERNS, max_chars=500)
        )

        if not has_first_name:
            df.at[idx, "no_first_name"] = True
            # Recalculate num_issues after updating no_first_name
            num_issues_count = 0
            for issue_col in ISSUE_WEIGHTS.keys():
                if issue_col in df.columns and pd.notna(row[issue_col]) and row[issue_col]:
                    num_issues_count += 1
            df.at[idx, "num_issues"] = num_issues_count

    # High-level summary for EDA
    summary_lines = []
    print("\n" + "=" * 80)
    print("EMAIL DATA EXPLORATION SUMMARY")
    print("=" * 80)
    summary_lines.append("# Email Data Exploration Summary\n\n")
    print(f"Total emails processed: {len(df)}")
    summary_lines.append(f"- **Total emails processed:** {len(df)}\n")
    print(f"Date range: {df['date'].min()} to {df['date'].max()}")
    summary_lines.append(
        f"- **Date range:** {df['date'].min()} to {df['date'].max()}\n"
    )
    print(f"Unique senders: {df['from'].nunique()}")
    summary_lines.append(f"- **Unique senders:** {df['from'].nunique()}\n")
    print(f"Average email size: {df['html_size_chars'].mean():.0f} characters")
    summary_lines.append(
        f"- **Average email size:** {df['html_size_chars'].mean():.0f} characters\n"
    )
    print(f"Average links per email: {df['num_links'].mean():.1f}")
    summary_lines.append(
        f"- **Average links per email:** {df['num_links'].mean():.1f}\n"
    )
    print(f"Average images per email: {df['num_images'].mean():.1f}")
    summary_lines.append(
        f"- **Average images per email:** {df['num_images'].mean():.1f}\n"
    )
    emails_with_car_makes = df["num_car_make_detected"].astype(bool).sum()
    print(
        f"Emails with car makes: {emails_with_car_makes} ({emails_with_car_makes / len(df) * 100:.1f}%)"
    )
    summary_lines.append(
        f"- **Emails with car makes:** {emails_with_car_makes} ({emails_with_car_makes / len(df) * 100:.1f}%)\n"
    )

    # Top senders
    print("\n" + "-" * 40)
    print("TOP 5 SENDERS")
    print("-" * 40)
    summary_lines.append("\n## Top 5 Senders\n\n")
    for i, (sender, count) in enumerate(df["from"].value_counts().head().items(), 1):
        print(f"  {i}. {sender}: {count} emails")
        summary_lines.append(f"{i}. {sender}: {count} emails\n")
    summary_lines.append("\n")

    # Car make detection summary
    all_cars = [car for sublist in df["car_make_model"].dropna() for car in sublist]
    if all_cars:
        # Separate makes and models
        makes = [car for car in all_cars if car in CAR_MAKES_LOWER]
        models = [car for car in all_cars if car in CAR_MODELS_LOWER]
        print("\n" + "-" * 40)
        print("TOP 5 DETECTED CAR MAKES")
        print("-" * 40)
        summary_lines.append("## Top 5 Detected Car Makes\n\n")
        make_counts = pd.Series(makes).value_counts()
        for i, (make, count) in enumerate(make_counts.head().items(), 1):
            print(f"  {i}. {make}: {count} occurrences")
            summary_lines.append(f"{i}. {make}: {count} occurrences\n")
        summary_lines.append("\n")
        print("\n" + "-" * 40)
        print("TOP 5 DETECTED CAR MODELS")
        print("-" * 40)
        summary_lines.append("## Top 5 Detected Car Models\n\n")
        model_counts = pd.Series(models).value_counts()
        for i, (model, count) in enumerate(model_counts.head().items(), 1):
            print(f"  {i}. {model}: {count} occurrences")
            summary_lines.append(f"{i}. {model}: {count} occurrences\n")
        summary_lines.append("\n")

    # Content analysis
    alt_texts = df["alt_texts"].apply(safe_eval_or_keep)
    non_empty_alt_texts = alt_texts.apply(lambda x: [alt for alt in x if alt.strip()])
    print("\n" + "-" * 40)
    print("CONTENT ANALYSIS")
    print("-" * 40)
    summary_lines.append("## Content Analysis\n\n")
    print(f"  - Emails with alt text: {(non_empty_alt_texts.apply(len) > 0).sum()}")
    summary_lines.append(
        f"- **Emails with alt text:** {(non_empty_alt_texts.apply(len) > 0).sum()}\n"
    )
    print(f"  - Emails without alt text: {(non_empty_alt_texts.apply(len) == 0).sum()}")
    summary_lines.append(
        f"- **Emails without alt text:** {(non_empty_alt_texts.apply(len) == 0).sum()}\n"
    )
    print(f"  - Average alt texts per email: {alt_texts.apply(len).mean():.1f}")
    summary_lines.append(
        f"- **Average alt texts per email:** {alt_texts.apply(len).mean():.1f}\n"
    )
    summary_lines.append("\n")

    # Offer analysis
    emails_with_offers = (~df["no_offer"]).sum()
    emails_without_offers = df["no_offer"].sum()
    print(
        f"  - Emails with offers: {emails_with_offers} ({emails_with_offers / len(df) * 100:.1f}%)"
    )
    summary_lines.append(
        f"- **Emails with offers:** {emails_with_offers} ({emails_with_offers / len(df) * 100:.1f}%)\n"
    )
    print(
        f"  - Emails without offers: {emails_without_offers} ({emails_without_offers / len(df) * 100:.1f}%)"
    )
    summary_lines.append(
        f"- **Emails without offers:** {emails_without_offers} ({emails_without_offers / len(df) * 100:.1f}%)\n"
    )
    summary_lines.append("\n")

    # Domain analysis
    all_domains = [
        domain for sublist in df["unique_link_domains"].dropna() for domain in sublist
    ]
    if all_domains:
        domain_counts = pd.Series(all_domains).value_counts()
        print("\n" + "-" * 40)
        print("TOP 5 LINKED DOMAINS")
        print("-" * 40)
        summary_lines.append("## Top 5 Linked Domains\n\n")
        for i, (domain, count) in enumerate(domain_counts.head().items(), 1):
            print(f"  {i}. {domain}: {count} occurrences")
            summary_lines.append(f"{i}. {domain}: {count} occurrences\n")
        summary_lines.append("\n")

    descriptive_columns = [
        "file_name",
        "from",
        "to",
        "subject",
        "date",
        "html_size_chars",
        "num_links",
        "all_links",
        "num_images",
        "all_image_srcs",
        "alt_texts",
        "car_make_model",
        "num_car_make_detected",
        "no_subject",
        "no_from",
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
    ]

    # Create results directory if it doesn't exist
    EMAIL_ANALYSIS_CSV.parent.mkdir(parents=True, exist_ok=True)
    df[descriptive_columns].to_csv(EMAIL_ANALYSIS_CSV, index=False)
    print(
        f"\nDescriptive data saved to {EMAIL_ANALYSIS_CSV} with {len(descriptive_columns)} columns"
    )

    # Write EDA summary to markdown file
    EMAIL_SUMMARY_MD.parent.mkdir(parents=True, exist_ok=True)
    with open(EMAIL_SUMMARY_MD, "w", encoding="utf-8") as f:
        f.write("".join(summary_lines))
    print(f"EDA summary saved to {EMAIL_SUMMARY_MD}")

    print("=" * 80)

    print("\n" + "=" * 60)
    print("GENERATING DATA EXPLORATION VISUALIZATIONS")
    print("=" * 60)
    plt.style.use("seaborn-v0_8-darkgrid")
    # Create visualizations directory if it doesn't exist
    VISUALIZATIONS_DIR.mkdir(parents=True, exist_ok=True)
    # Email volume over time
    if not df["date"].isna().all() and len(df["date"].dropna()) > 0:
        plt.figure(figsize=(12, 8))
        df["date"].dropna().value_counts().sort_index().plot(kind="line")
        plt.title("Email Volume Over Time")
        plt.xlabel("Date")
        plt.ylabel("Number of Emails")
        plt.tight_layout()
        plt.savefig(VISUALIZATIONS_DIR / "email_volume_over_time.png")
        plt.show()
        print("Generated visualizations/email_volume_over_time.png")
    else:
        print("Skipped email volume plot - no valid date data")

    # Car content detection
    plt.figure(figsize=(10, 8))
    df["car_detection_status"] = df["num_car_make_detected"].apply(
        lambda x: "Car Content" if x > 0 else "No Car Content"
    )
    df["car_detection_status"].value_counts().plot(
        kind="pie", autopct="%1.1f%%", startangle=90, colors=["skyblue", "lightcoral"]
    )
    plt.title("Email Car Content Distribution")
    plt.ylabel("")
    plt.tight_layout()
    plt.savefig(VISUALIZATIONS_DIR / "car_content_distribution.png")
    plt.show()
    print("Generated visualizations/car_content_distribution.png")

    # Offer content detection
    plt.figure(figsize=(10, 8))
    df["offer_status"] = df["no_offer"].apply(
        lambda x: "No Offers" if x else "Has Offers"
    )
    df["offer_status"].value_counts().plot(
        kind="pie", autopct="%1.1f%%", startangle=90, colors=["lightgreen", "lightgray"]
    )
    plt.title("Email Offer Content Distribution")
    plt.ylabel("")
    plt.tight_layout()
    plt.savefig(VISUALIZATIONS_DIR / "offer_content_distribution.png")
    plt.show()
    print("Generated visualizations/offer_content_distribution.png")

    # Top car makes and models (separate charts)
    all_detected_cars = [
        car for sublist in df["car_make_model"].dropna() for car in sublist
    ]
    if all_detected_cars:
        # Separate makes and models
        makes = [car for car in all_detected_cars if car in CAR_MAKES_LOWER]
        models = [car for car in all_detected_cars if car in CAR_MODELS_LOWER]
        # Top car makes
        if makes:
            make_counts = pd.Series(makes).value_counts().head(8)
            plt.figure(figsize=(12, 8))
            sns.barplot(x=make_counts.values, y=make_counts.index, color="steelblue")
            plt.title("Top 10 Car Makes Detected")
            plt.xlabel("Number of Occurrences")
            plt.tight_layout()
            plt.savefig(VISUALIZATIONS_DIR / "top_car_makes.png")
            plt.show()
            print("Generated visualizations/top_car_makes.png")
        # Top car models
        if models:
            model_counts = pd.Series(models).value_counts().head(8)
            plt.figure(figsize=(12, 8))
            sns.barplot(x=model_counts.values, y=model_counts.index, color="purple")
            plt.title("Top 10 Car Models Detected")
            plt.xlabel("Number of Occurrences")
            plt.tight_layout()
            plt.savefig(VISUALIZATIONS_DIR / "top_car_models.png")
            plt.show()
            print("Generated visualizations/top_car_models.png")
    else:
        print("Skipped car content plots - no car content detected")

    return df


# =============================================================================
# POST-ANALYSIS EXECUTION FUNCTION
# =============================================================================
def run_post_analysis(
    df: pd.DataFrame, output_csv: str | Path = BASELINE_DETECTION_CSV
) -> None:
    """Writes post-analysis issue detection outputs and summary artifacts."""
    print("=" * 80)
    print("Email Analysis - Post-Analysis Issue Detection")
    print("=" * 80)

    print(f"Processing {len(df)} emails from dataframe...")

    print("Running post-analysis issue detection...")
    # All issue detection is now done in EDA - just use the dataframe as-is
    df_with_issues = df

    # High-level summary for post-analysis
    summary_lines = []
    print("\n" + "=" * 80)
    print("POST-ANALYSIS SUMMARY")
    print("=" * 80)
    summary_lines.append("# Post-Analysis Summary\n\n")

    # Calculate weighted severity scores
    df["weighted_severity"] = df.apply(calculate_weighted_severity, axis=1)

    total_emails = len(df)
    emails_with_issues = (df["num_issues"] > 0).sum()
    emails_without_issues = (df["num_issues"] == 0).sum()
    avg_issues = df["num_issues"].mean()
    max_issues = df["num_issues"].max()
    avg_weighted_severity = df["weighted_severity"].mean()
    max_weighted_severity = df["weighted_severity"].max()

    print(f"Total emails analyzed: {total_emails}")
    summary_lines.append(f"- **Total emails analyzed:** {total_emails}\n")
    print(
        f"Emails with issues: {emails_with_issues} ({emails_with_issues / total_emails * 100:.1f}%)"
    )
    summary_lines.append(
        f"- **Emails with issues:** {emails_with_issues} ({emails_with_issues / total_emails * 100:.1f}%)\n"
    )
    print(
        f"Emails without issues: {emails_without_issues} ({emails_without_issues / total_emails * 100:.1f}%)"
    )
    summary_lines.append(
        f"- **Emails without issues:** {emails_without_issues} ({emails_without_issues / total_emails * 100:.1f}%)\n"
    )
    print(f"Average issues per email: {avg_issues:.1f}")
    summary_lines.append(f"- **Average issues per email:** {avg_issues:.1f}\n")
    print(f"Max issues in single email: {max_issues}")
    summary_lines.append(f"- **Max issues in single email:** {max_issues}\n")
    print(f"Average weighted severity: {avg_weighted_severity:.1f}")
    summary_lines.append(
        f"- **Average weighted severity:** {avg_weighted_severity:.1f}\n"
    )
    print(f"Max weighted severity: {max_weighted_severity}")
    summary_lines.append(f"- **Max weighted severity:** {max_weighted_severity}\n")

    # Quality assessment based on weighted severity
    if avg_weighted_severity <= 3:
        quality_status = "EXCELLENT"
    elif avg_weighted_severity <= 6:
        quality_status = "GOOD"
    elif avg_weighted_severity <= 9:
        quality_status = "NEEDS IMPROVEMENT"
    else:
        quality_status = "CRITICAL"

    print(f"\nOverall Email Quality: {quality_status}")
    summary_lines.append(f"\n## Overall Email Quality: {quality_status}\n\n")
    print(f"  - {emails_without_issues} emails are issue-free")
    summary_lines.append(f"- **{emails_without_issues}** emails are issue-free\n")
    print(f"  - {emails_with_issues} emails need attention")
    summary_lines.append(f"- **{emails_with_issues}** emails need attention\n")

    # Categorized issue breakdown
    print("\n" + "=" * 60)
    print("ISSUE DETECTION BREAKDOWN BY CATEGORY")
    print("=" * 60)
    summary_lines.append("\n## Issue Detection Breakdown by Category\n\n")

    # Content Quality Issues
    print("\n" + "-" * 40)
    print("CONTENT QUALITY ISSUES")
    print("-" * 40)
    summary_lines.append("### Content Quality Issues\n\n")
    content_issues = {
        "no_subject": "Missing subject line",
        "no_first_name": "Missing personalization (first name)",
        "no_offer": "Missing offer details",
    }
    for col, description in content_issues.items():
        if col in df_with_issues.columns:
            count = df_with_issues[col].sum()
            percentage = count / total_emails * 100
            weight = ISSUE_WEIGHTS.get(col, 1)
            severity_level = (
                "CRITICAL" if weight == 3 else "HIGH" if weight == 2 else "MEDIUM"
            )
            print(
                f"  [{severity_level}] {description}: {count} emails ({percentage:.1f}%) [Weight: {weight}]"
            )
            summary_lines.append(
                f"- **[{severity_level}]** {description}: {count} emails ({percentage:.1f}%) [Weight: {weight}]\n"
            )

    # Technical Issues
    print("\n" + "-" * 40)
    print("TECHNICAL ISSUES")
    print("-" * 40)
    summary_lines.append("\n### Technical Issues\n\n")
    technical_issues = {
        "has_broken_links": "Broken or empty links",
        "no_phone_number": "Missing phone number",
        "no_unsub_link": "Missing unsubscribe link",
    }
    for col, description in technical_issues.items():
        if col in df_with_issues.columns:
            count = df_with_issues[col].sum()
            percentage = count / total_emails * 100
            weight = ISSUE_WEIGHTS.get(col, 1)
            severity_level = (
                "CRITICAL" if weight == 3 else "HIGH" if weight == 2 else "MEDIUM"
            )
            print(
                f"  [{severity_level}] {description}: {count} emails ({percentage:.1f}%) [Weight: {weight}]"
            )
            summary_lines.append(
                f"- **[{severity_level}]** {description}: {count} emails ({percentage:.1f}%) [Weight: {weight}]\n"
            )

    # Marketing & Analytics Issues
    print("\n" + "-" * 40)
    print("MARKETING & ANALYTICS ISSUES")
    print("-" * 40)
    summary_lines.append("\n### Marketing & Analytics Issues\n\n")
    marketing_issues = {
        "no_utm": "Missing UTM parameters",
        "no_required_utm": "Missing required UTM parameters",
    }
    for col, description in marketing_issues.items():
        if col in df_with_issues.columns:
            count = df_with_issues[col].sum()
            percentage = count / total_emails * 100
            weight = ISSUE_WEIGHTS.get(col, 1)
            severity_level = (
                "CRITICAL" if weight == 3 else "HIGH" if weight == 2 else "MEDIUM"
            )
            print(
                f"  [{severity_level}] {description}: {count} emails ({percentage:.1f}%) [Weight: {weight}]"
            )
            summary_lines.append(
                f"- **[{severity_level}]** {description}: {count} emails ({percentage:.1f}%) [Weight: {weight}]\n"
            )

    # Block Completeness Statistics
    print("\n" + "-" * 40)
    print("STRUCTURAL / BLOCK COMPLETENESS")
    print("-" * 40)
    summary_lines.append("\n### Structural / Block Completeness\n\n")
    block_names = {
        "no_subject": "Subject",
        "no_header": "Header",
        "no_hero": "Hero",
        "no_body": "Body",
        "no_view_online": "View Online",
        "no_footer": "Footer",
    }
    for col, block_name in block_names.items():
        if col in df_with_issues.columns:
            count = df_with_issues[col].sum()
            percentage = count / total_emails * 100
            print(f"  Missing {block_name}: {count} emails ({percentage:.1f}%)")
            summary_lines.append(
                f"- **Missing {block_name}:** {count} emails ({percentage:.1f}%)\n"
            )

    # Most problematic emails with detailed analysis (by weighted severity)
    summary_lines.append("\n## Most Problematic Emails (High Severity)\n\n")
    high_severity_emails = df_with_issues[
        df_with_issues["weighted_severity"] >= 6
    ].sort_values("weighted_severity", ascending=False)
    if len(high_severity_emails) > 0:
        print("\n" + "=" * 60)
        print("MOST PROBLEMATIC EMAILS (HIGH SEVERITY)")
        print("=" * 60)
        for i, (_, row) in enumerate(high_severity_emails.head(5).iterrows(), 1):
            print(
                f"\n{i}. {row['file_name']} - {row['num_issues']} issues (Severity: {row['weighted_severity']})"
            )
            summary_lines.append(f"### {i}. {row['file_name']}\n\n")

            # Show specific issues for this email with their weights
            specific_issues = []
            for col in df_with_issues.columns:
                if col.startswith("no_") or col in ["has_broken_links"]:
                    if row[col]:
                        weight = ISSUE_WEIGHTS.get(col, 1)
                        issue_name = col.replace("no_", "").replace("_", " ").title()
                        specific_issues.append(f"{issue_name} (W:{weight})")

            if specific_issues:
                print(f"   Issues: {', '.join(specific_issues)}")
                summary_lines.append(f"- **Issues:** {', '.join(specific_issues)}\n")
                summary_lines.append(f"- **Number of issues:** {row['num_issues']}\n")
                summary_lines.append(
                    f"- **Severity score:** {row['weighted_severity']}\n\n"
                )
    else:
        print("\nNo emails with high severity found - excellent quality!")
        summary_lines.append(
            "No emails with high severity found - excellent quality!\n\n"
        )

    # Issue severity distribution with insights (by weighted severity)
    print("\n" + "=" * 60)
    print("ISSUE SEVERITY DISTRIBUTION")
    print("=" * 60)
    summary_lines.append("\n## Issue Severity Distribution\n\n")
    severity_counts = df_with_issues["weighted_severity"].value_counts().sort_index()
    for severity, count in severity_counts.items():
        percentage = count / total_emails * 100
        if severity == 0:
            status = "[PERFECT]"
        elif severity <= 3:
            status = "[GOOD]"
        elif severity <= 6:
            status = "[NEEDS ATTENTION]"
        elif severity <= 9:
            status = "[HIGH RISK]"
        else:
            status = "[CRITICAL]"
        print(f"  Severity {severity}: {count} emails ({percentage:.1f}%) {status}")
        summary_lines.append(
            f"- **Severity {severity}:** {count} emails ({percentage:.1f}%) {status}\n"
        )

    # Actionable recommendations
    print("\n" + "=" * 60)
    print("ACTIONABLE RECOMMENDATIONS")
    print("=" * 60)

    # Get top issues for recommendations
    issue_counts = {}
    for col in df_with_issues.columns:
        if col.startswith("no_") or col in ["has_broken_links"]:
            issue_counts[col] = df_with_issues[col].sum()

    top_issues = sorted(issue_counts.items(), key=lambda x: x[1], reverse=True)[:3]

    if top_issues:
        print("\nPriority fixes based on frequency:")
        for i, (issue_col, count) in enumerate(top_issues, 1):
            percentage = count / total_emails * 100
            issue_name = issue_col.replace("no_", "").replace("_", " ").title()

            if issue_col == "no_subject":
                recommendation = "Add compelling subject lines to all emails"
            elif issue_col == "no_first_name":
                recommendation = "Implement personalization with recipient names"
            elif issue_col == "no_phone_number":
                recommendation = "Include customer service phone numbers"
            elif issue_col == "no_unsub_link":
                recommendation = "Add unsubscribe links for compliance"
            elif issue_col == "has_broken_links":
                recommendation = "Audit and fix all broken links"
            elif issue_col == "no_utm":
                recommendation = "Add UTM parameters for campaign tracking"
            else:
                recommendation = f"Address {issue_name.lower()} issues"

            print(f"  {i}. {issue_name} ({count} emails, {percentage:.1f}%)")
            print(f"     → {recommendation}")

    # Quality improvement targets
    print("\nQUALITY IMPROVEMENT TARGETS:")
    print(f"  - Current average: {avg_issues:.1f} issues per email")
    print("  - Target: ≤ 2 issues per email")
    print(f"  - Emails to fix: {emails_with_issues} emails")
    print(
        f"  - Potential improvement: {((avg_issues - 2) / avg_issues * 100):.1f}% reduction in issues"
    )

    # Generate post-analysis visualizations
    print("\n" + "=" * 60)
    print("GENERATING POST-ANALYSIS VISUALIZATIONS")
    print("=" * 60)

    # Create visualizations directory if it doesn't exist
    VISUALIZATIONS_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Issue severity distribution pie chart (by weighted severity)
    plt.figure(figsize=(10, 8))
    severity_labels = []
    severity_sizes = []
    colors = []

    for severity, count in severity_counts.items():
        if count > 0:
            if severity == 0:
                label = "Perfect (0 severity)"
                color = "#2ecc71"  # Green
            elif severity <= 3:
                label = f"Good (severity {severity})"
                color = "#f39c12"  # Orange
            elif severity <= 6:
                label = f"Needs Attention (severity {severity})"
                color = "#e67e22"  # Dark orange
            elif severity <= 9:
                label = f"High Risk (severity {severity})"
                color = "#c0392b"  # Dark red
            else:
                label = f"Critical (severity {severity})"
                color = "#e74c3c"  # Red

            severity_labels.append(label)
            severity_sizes.append(count)
            colors.append(color)

    plt.pie(
        severity_sizes,
        labels=severity_labels,
        colors=colors,
        autopct="%1.1f%%",
        startangle=90,
    )
    plt.title(
        "Email Quality Distribution by Weighted Severity",
        fontsize=14,
        fontweight="bold",
    )
    plt.axis("equal")
    plt.tight_layout()
    plt.savefig(
        VISUALIZATIONS_DIR / "email_quality_distribution.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.show()
    print("Generated visualizations/email_quality_distribution.png")

    # 2. Top issues bar chart with severity weights
    if issue_counts:
        plt.figure(figsize=(12, 8))
        issue_names = []
        issue_values = []
        issue_colors = []

        for issue_col, count in sorted(
            issue_counts.items(), key=lambda x: x[1], reverse=True
        ):
            weight = ISSUE_WEIGHTS.get(issue_col, 1)
            issue_name = issue_col.replace("no_", "").replace("_", " ").title()
            issue_names.append(f"{issue_name} (W:{weight})")
            issue_values.append(count)

            # Color code by severity
            if weight == 3:
                issue_colors.append("#e74c3c")  # Red for critical
            elif weight == 2:
                issue_colors.append("#e67e22")  # Orange for high
            else:
                issue_colors.append("#3498db")  # Blue for medium

        bars = plt.bar(
            range(len(issue_names)), issue_values, color=issue_colors, alpha=0.7
        )
        plt.xlabel("Issue Type (W = Weight)", fontweight="bold")
        plt.ylabel("Number of Emails", fontweight="bold")
        plt.title(
            "Most Common Email Issues by Frequency and Severity",
            fontsize=14,
            fontweight="bold",
        )
        plt.xticks(range(len(issue_names)), issue_names, rotation=45, ha="right")

        # Add value labels on bars
        for bar, value in zip(bars, issue_values):
            plt.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 0.5,
                str(value),
                ha="center",
                va="bottom",
                fontweight="bold",
            )

        # Add legend for severity levels
        from matplotlib.patches import Patch

        legend_elements = [
            Patch(facecolor="#e74c3c", alpha=0.7, label="Critical (W:3)"),
            Patch(facecolor="#e67e22", alpha=0.7, label="High (W:2)"),
            Patch(facecolor="#3498db", alpha=0.7, label="Medium (W:1)"),
        ]
        plt.legend(handles=legend_elements, loc="upper right")

        plt.tight_layout()
        plt.savefig(
            VISUALIZATIONS_DIR / "top_email_issues.png", dpi=300, bbox_inches="tight"
        )
        plt.show()
        print("Generated visualizations/top_email_issues.png")

    # 3. Weighted severity histogram
    plt.figure(figsize=(12, 8))
    plt.hist(
        df_with_issues["weighted_severity"],
        bins=range(0, int(max_weighted_severity) + 2),
        color="#9b59b6",
        alpha=0.7,
        edgecolor="black",
    )
    plt.xlabel("Weighted Severity Score", fontweight="bold")
    plt.ylabel("Number of Emails", fontweight="bold")
    plt.title(
        "Distribution of Weighted Severity Scores", fontsize=14, fontweight="bold"
    )
    plt.axvline(
        avg_weighted_severity,
        color="red",
        linestyle="--",
        linewidth=2,
        label=f"Average: {avg_weighted_severity:.1f}",
    )
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(
        VISUALIZATIONS_DIR / "weighted_severity_histogram.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.show()
    print("Generated visualizations/weighted_severity_histogram.png")

    # 4. Block completeness bar chart
    block_names = {
        "no_subject": "Subject",
        "no_header": "Header",
        "no_hero": "Hero",
        "no_body": "Body",
        "no_view_online": "View Online",
        "no_footer": "Footer",
    }
    block_counts = {}
    block_labels = []
    for col, block_name in block_names.items():
        if col in df_with_issues.columns:
            count = df_with_issues[col].sum()
            block_counts[block_name] = count
            block_labels.append(block_name)

    if block_counts:
        plt.figure(figsize=(12, 8))
        blocks = list(block_counts.keys())
        counts = list(block_counts.values())
        colors = ["#e74c3c" if count > 0 else "#2ecc71" for count in counts]

        bars = plt.bar(range(len(blocks)), counts, color=colors, alpha=0.7)
        plt.xlabel("Email Block", fontweight="bold")
        plt.ylabel("Number of Emails Missing Block", fontweight="bold")
        plt.title(
            "Email Block Completeness - Missing Blocks",
            fontsize=14,
            fontweight="bold",
        )
        plt.xticks(range(len(blocks)), blocks, rotation=45, ha="right")

        # Add value labels on bars
        for bar, value in zip(bars, counts):
            if value > 0:
                plt.text(
                    bar.get_x() + bar.get_width() / 2,
                    bar.get_height() + 0.5,
                    str(value),
                    ha="center",
                    va="bottom",
                    fontweight="bold",
                )

        # Add legend
        from matplotlib.patches import Patch

        legend_elements = [
            Patch(facecolor="#2ecc71", alpha=0.7, label="All Present"),
            Patch(facecolor="#e74c3c", alpha=0.7, label="Missing"),
        ]
        plt.legend(handles=legend_elements, loc="upper right")

        plt.tight_layout()
        plt.savefig(
            VISUALIZATIONS_DIR / "block_completeness.png", dpi=300, bbox_inches="tight"
        )
        plt.show()
        print("Generated visualizations/block_completeness.png")

    # Save final results with issues
    # Anomaly detection columns
    final_columns = [
        "file_name",
        "no_subject",
        "no_from",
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

    # Create results directory if it doesn't exist
    Path(output_csv).parent.mkdir(parents=True, exist_ok=True)
    df_with_issues[final_columns].to_csv(output_csv, index=False)
    print(
        f"\nAnomaly detection data saved to {output_csv} with {len(final_columns)} columns"
    )

    # Write issues summary to markdown file
    BASELINE_SUMMARY_MD.parent.mkdir(parents=True, exist_ok=True)
    with open(BASELINE_SUMMARY_MD, "w", encoding="utf-8") as f:
        f.write("".join(summary_lines))
    print(f"Issues summary saved to {BASELINE_SUMMARY_MD}")

    print("=" * 80)

    print("\n" + "=" * 80)
    print("Post-analysis complete!")
    print("=" * 80)

    return df_with_issues


# =============================================================================
# MAIN EXECUTION
# =============================================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Email Analysis Script - EDA and issue detection"
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Limit the number of email files to process (default: None, process all)",
    )
    args = parser.parse_args()

    email_analysis_df = run_eda(BUCKET_NAME, PREFIX, limit=args.limit)
    baseline_detection_df = run_post_analysis(email_analysis_df)
