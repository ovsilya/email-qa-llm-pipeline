"""
GenAI Email Detection Script using AWS Bedrock

Uses Claude 4 Sonnet to detect problematic emails by analyzing HTML content.
This script provides an alternative to the rule-based detection in baseline_detection.py.

Features:
- AWS Bedrock integration with Claude 4 Sonnet
- Configurable email processing limits
- Same issue detection as baseline (9 issue types)
- Weighted severity scoring
- CSV output for comparison with baseline results
"""

# =============================================================================
# IMPORTS AND SETUP
# =============================================================================
import argparse
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from inspect import cleandoc
from pathlib import Path
from typing import Optional

import boto3
import pandas as pd
from baseline_detection import ISSUE_WEIGHTS as BASELINE_ISSUE_WEIGHTS
from baseline_detection import (
    calculate_weighted_severity as baseline_calculate_weighted_severity,
)
from baseline_detection import (
    # detect_email_blocks,  # REMOVED: All issues now detected by LLM only
    extract_html_content,
    fetch_file,
    list_files,
    parse_eml_content,
)
from botocore.exceptions import ClientError
from config import (
    BEDROCK_MODEL_ID,
    BEDROCK_REGION,
    BUCKET_NAME,
    PREFIX,
    RESULTS_DIR,
)
from tqdm import tqdm

# =============================================================================
# CONFIGURATION AND CONSTANTS
# =============================================================================

# Output file paths - save to same directory as this script
try:
    # Get the directory where this script is located
    OUTPUT_DIR = Path(__file__).parent
except NameError:
    # Fallback if __file__ not available (shouldn't happen in normal execution)
    OUTPUT_DIR = Path("output")
GENAI_DETECTION_CSV = OUTPUT_DIR / "genai_detection_results.csv"
GENAI_SUMMARY_MD = OUTPUT_DIR / "genai_detection_summary.md"
# Default prompt file (can be overridden via --prompt argument)
DEFAULT_PROMPT_FILE = "detection_prompt_v5.txt"

# Import vision fallback module (optional — disabled when the module is absent)
try:
    from vision_fallback import (
        ENABLE_VISION_FALLBACK,
        run_vision_fallback,
    )
except ImportError:
    ENABLE_VISION_FALLBACK = False

    def run_vision_fallback(*args, **kwargs):
        raise RuntimeError("vision_fallback module is not available")

s3_client = boto3.client("s3")
bedrock_client = boto3.client(
    service_name="bedrock-runtime", region_name=BEDROCK_REGION
)


# Import prompt and reporting utilities
from prompt_utils import create_detection_prompt
from reporting import generate_genai_summary, print_console_summary, save_results

# Import batch processing utilities
from batch_utils import (
    organize_emails_by_batch,
    load_progress,
    save_progress,
    verify_s3_access,
    process_batch,
)

# =============================================================================
# GENAI DETECTION FUNCTIONS
# =============================================================================


def detect_issues_with_genai(
    eml_content: str, subject: str, to_email: str, prompt_file: str | Path, html_content: str | None = None
) -> dict[str, str | bool | dict[str, bool]]:
    """Detects email issues using Claude via Bedrock with optional vision fallback.
    
    The LLM receives the entire raw .eml file content and must parse it to extract
    headers, HTML content, find links, and decode URLs itself without preprocessing.
    
    Args:
        eml_content: Raw .eml file content as string (decoded from bytes)
        subject: Email subject line
        to_email: Recipient email address
        prompt_file: Path to the prompt template file
        html_content: Optional HTML content (for vision fallback if needed)
    """

    try:
        # Use the configured model directly
        model_id = BEDROCK_MODEL_ID

        # Create the prompt with raw .eml content (no preprocessing, no truncation)
        prompt = create_detection_prompt(eml_content, subject, to_email, prompt_file, OUTPUT_DIR)

        # Prepare the request with extended thinking for complex HTML parsing and QA analysis
        # Note: When thinking is enabled, temperature and top_p are not compatible and must be omitted
        request_body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 4096,  # Increased to 4096 to ensure JSON response is not truncated (prompt v5 has 15 issues)
            "thinking": {
                "type": "enabled",
                "budget_tokens": 1024,  # Extended thinking budget for complex HTML parsing and reasoning
            },
            "messages": [{"role": "user", "content": prompt}],
        }

        # Make the API call with retry logic
        # Increased retries for rate limit handling (especially "Too many tokens" errors)
        max_retries = 5
        for attempt in range(max_retries):
            try:
                response = bedrock_client.invoke_model(
                    modelId=model_id, body=json.dumps(request_body)
                )

                # Parse the response
                response_body = json.loads(response["body"].read())
                content = response_body.get("content", [])

                if content and len(content) > 0:
                    # With extended thinking enabled, response contains both "thinking" and "text" content blocks
                    # Find the text block (which contains the JSON response)
                    response_text = ""
                    for content_block in content:
                        if content_block.get("type") == "text":
                            response_text = content_block.get("text", "")
                            break
                    
                    # Fallback: if no text block found, try first content block (for backward compatibility)
                    if not response_text and len(content) > 0:
                        response_text = content[0].get("text", "")

                    # Extract JSON from response
                    try:
                        # Find JSON in the response (handle cases where there might be extra text)
                        json_start = response_text.find("{")
                        json_end = response_text.rfind("}") + 1

                        if json_start != -1 and json_end > json_start:
                            json_str = response_text[json_start:json_end]
                            try:
                                result = json.loads(json_str)
                            except json.JSONDecodeError as json_err:
                                # If JSON parsing fails, log the problematic JSON for debugging
                                if attempt < max_retries - 1:
                                    print(f"Retry {attempt + 1}/{max_retries}: JSON decode error: {json_err}, retrying...")
                                    print(f"  JSON snippet (first 500 chars): {json_str[:500]}")
                                    print(f"  JSON snippet (last 200 chars): {json_str[-200:]}")
                                    continue
                                else:
                                    # On final attempt, return error with more context
                                    return {
                                        "success": False,
                                        "error": f"JSON parsing error: {json_err}. JSON may be truncated or malformed.",
                                        "raw_response": response_text[:2000],  # Include more context
                                        "vision_fallback_used": False,
                                    }
                            
                            # Validate that result is a dictionary
                            if not isinstance(result, dict):
                                if attempt < max_retries - 1:
                                    print(f"Retry {attempt + 1}/{max_retries}: Response is not a dict (got {type(result)}), retrying...")
                                    continue
                                else:
                                    return {
                                        "success": False,
                                        "error": f"Response is not a dict, got {type(result)}: {str(result)[:200]}",
                                        "raw_response": response_text[:1000],
                                        "vision_fallback_used": False,
                                    }

                            # Validate that all required keys are present
                            # All 15 issues are now detected by LLM (prompt v5)
                            required_keys = [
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
                            ]

                            # First, ensure result is a dict and clean up any invalid keys
                            if not isinstance(result, dict):
                                if attempt < max_retries - 1:
                                    print(f"Retry {attempt + 1}/{max_retries}: Response is not a dict (got {type(result)}), retrying...")
                                    continue
                                else:
                                    return {
                                        "success": False,
                                        "error": f"Response is not a dict, got {type(result)}: {str(result)[:200]}",
                                        "raw_response": response_text[:1000],
                                        "vision_fallback_used": False,
                                    }
                            
                            # Remove any invalid keys (non-string keys or keys with unexpected format)
                            valid_result = {}
                            for k, v in result.items():
                                if isinstance(k, str) and k in required_keys:
                                    # Only accept boolean values
                                    if isinstance(v, bool):
                                        valid_result[k] = v
                                    elif isinstance(v, (int, float)) and v in (0, 1):
                                        valid_result[k] = bool(v)
                                    else:
                                        # Invalid value type, default to False
                                        valid_result[k] = False
                            
                            result = valid_result

                            # Check for missing keys and handle gracefully
                            missing_keys = [
                                key for key in required_keys if key not in result
                            ]

                            if missing_keys:
                                # Default missing keys to False and log warning
                                for key in missing_keys:
                                    result[key] = False
                                if attempt < max_retries - 1:
                                    print(
                                        f"Retry {attempt + 1}/{max_retries}: Missing keys {missing_keys}, using defaults, retrying..."
                                    )
                                    print(f"  Available keys in response: {list(result.keys())}")
                                    print(f"  JSON snippet (last 300 chars): {json_str[-300:]}")
                                    continue
                                else:
                                    # Even on final attempt, use defaults but log warning
                                    print(
                                        f"WARN: Missing keys {missing_keys} in final response, defaulting to False"
                                    )
                                    print(f"  Available keys in response: {list(result.keys())}")

                            # Ensure all required keys exist (fill any remaining missing with defaults)
                            for key in required_keys:
                                if key not in result:
                                    result[key] = False

                            # Optionally run vision fallback if enabled and text likely missed info
                            vision_fallback_used = False
                            if ENABLE_VISION_FALLBACK and html_content:
                                mm_json = run_vision_fallback(
                                    prompt=prompt,
                                    html_content=html_content,
                                    model_id=model_id,
                                    bedrock_client=bedrock_client,
                                    budget_tokens=1024,
                                    max_tokens=4096,  # Increased to match main request
                                )
                                if mm_json:
                                    vision_fallback_used = True
                                    # Merge vision results with text results (conservative OR on booleans)
                                    for k in result.keys():
                                        if isinstance(result.get(k), bool) and isinstance(mm_json.get(k), bool):
                                            result[k] = result[k] or mm_json[k]
                                    # Append raw text for debugging (if available)
                                    response_text = response_text + "\n\n[VISION_FALLBACK]\n"

                            # Add delay between API calls to reduce token throughput and avoid rate limits
                            time.sleep(1.0)

                            return {
                                "success": True,
                                "issues": result,
                                "raw_response": response_text,
                                "vision_fallback_used": vision_fallback_used,
                            }
                        else:
                            if attempt < max_retries - 1:
                                print(
                                    f"Retry {attempt + 1}/{max_retries}: No valid JSON, retrying..."
                                )
                                continue
                            return {
                                "success": False,
                                "error": "No valid JSON found in response",
                                "raw_response": response_text,
                            }

                    except json.JSONDecodeError as e:
                        if attempt < max_retries - 1:
                            print(
                                f"Retry {attempt + 1}/{max_retries}: JSON error, retrying..."
                            )
                            continue
                        return {
                            "success": False,
                            "error": f"JSON parsing error: {e}",
                            "raw_response": response_text,
                            "vision_fallback_used": False,
                        }
                else:
                    if attempt < max_retries - 1:
                        print(
                            f"Retry {attempt + 1}/{max_retries}: No content, retrying..."
                        )
                        continue
                    return {
                        "success": False,
                        "error": "No content in API response",
                        "raw_response": "",
                        "vision_fallback_used": False,
                    }
            except ClientError as e:
                error_code = e.response.get("Error", {}).get("Code", "Unknown")
                error_message = str(e)
                
                # Check for rate limiting errors
                is_rate_limit = (
                    "ThrottlingException" in str(error_code)
                    or "TooManyRequestsException" in str(error_code)
                    or "429" in error_message
                )
                
                # Check for "Too many tokens" error (requires longer backoff)
                is_token_limit = "Too many tokens" in error_message

                if attempt < max_retries - 1:
                    if is_rate_limit:
                        # Exponential backoff with jitter for rate limits
                        # Base wait: 2^attempt, with additional time for token limits
                        base_wait = 2**attempt
                        
                        if is_token_limit:
                            # "Too many tokens" errors: fixed 5 second wait
                            wait_time = 5
                            print(
                                f"Retry {attempt + 1}/{max_retries}: Token rate limit hit (Too many tokens), waiting {wait_time}s..."
                            )
                        else:
                            # Regular throttling: exponential backoff with jitter
                            jitter = random.uniform(0.5, 1.5)  # Add 50% jitter to avoid thundering herd
                            wait_time = int(base_wait * jitter)
                            # Cap at 60 seconds for regular throttling
                            wait_time = min(wait_time, 60)
                        print(
                            f"Retry {attempt + 1}/{max_retries}: Rate limit hit, waiting {wait_time}s..."
                        )
                        time.sleep(wait_time)
                    else:
                        # Non-rate-limit errors: shorter backoff
                        wait_time = min(2**attempt, 10)  # Cap at 10s
                        print(
                            f"Retry {attempt + 1}/{max_retries}: API error, retrying in {wait_time}s..."
                        )
                        time.sleep(wait_time)
                    continue
                return {
                    "success": False,
                    "error": f"API error: {e}",
                    "raw_response": "",
                    "vision_fallback_used": False,
                }

    except ClientError as e:
        error_code = e.response.get("Error", {}).get("Code", "Unknown")
        return {
            "success": False,
            "error": f"AWS Bedrock error ({error_code}): {e}",
            "raw_response": "",
            "vision_fallback_used": False,
        }
    except Exception as e:
        import traceback
        error_details = f"{type(e).__name__}: {str(e)}"
        # For KeyError, include more context about what key was accessed
        if isinstance(e, KeyError):
            error_details = f"{type(e).__name__}: {str(e)} (attempted to access key: {repr(e.args[0]) if e.args else 'unknown'})"
        # Include raw response if available for debugging
        raw_resp = response_text if 'response_text' in locals() else ""
        return {
            "success": False, 
            "error": f"Unexpected error: {error_details}", 
            "raw_response": raw_resp[:1000] if raw_resp else "",  # Include first 1000 chars for debugging
            "vision_fallback_used": False
        }


def calculate_weighted_severity(issues: dict[str, bool]) -> int:
    """Computes severity score by delegating to the baseline implementation."""
    row_like = pd.Series({k: bool(issues.get(k, False)) for k in BASELINE_ISSUE_WEIGHTS.keys()})
    return baseline_calculate_weighted_severity(row_like)


# =============================================================================
# MAIN PROCESSING FUNCTIONS
# =============================================================================
def process_single_email(
    key: str, bucket_name: str, prompt_file: str | Path
) -> dict[str, str | int | bool] | None:
    """Process a single email using GenAI detection.
    
    Args:
        key: S3 key of the email file
        bucket_name: S3 bucket name
        prompt_file: Path to the prompt template file
    """
    try:
        # Fetch and parse email
        eml_content_bytes = fetch_file(bucket_name, key)
        headers = parse_eml_content(eml_content_bytes)
        html_content = extract_html_content(eml_content_bytes)  # Still needed for block detection and vision fallback
        
        # Decode raw .eml content to string for LLM processing
        # Try to decode with UTF-8, fallback to latin-1 if needed
        try:
            eml_content_str = eml_content_bytes.decode("utf-8", errors="replace")
        except Exception:
            eml_content_str = eml_content_bytes.decode("latin-1", errors="replace")

        # Detect issues using GenAI (pass entire .eml content)
        genai_result = detect_issues_with_genai(
            eml_content_str, headers.get("subject", ""), headers.get("to", ""), prompt_file, html_content
        )

        if not genai_result["success"]:
            print(f"WARN: GenAI detection failed for {key}: {genai_result['error']}")
            return None

        # Prepare result
        result = {
            "file_name": key.split("/")[-1],
            "from": headers.get("from", ""),
            "to": headers.get("to", ""),
            "subject": headers.get("subject", ""),
            "date": headers.get("date", ""),
            "html_size_chars": len(html_content),
            "genai_success": True,
            "genai_error": None,
            "raw_response": genai_result.get("raw_response", ""),
            "vision_fallback_used": genai_result.get("vision_fallback_used", False),
        }

        # Add issue flags
        issues = genai_result.get("issues", {})
        if not isinstance(issues, dict):
            print(f"WARN: Invalid issues format for {key}: {type(issues)}, expected dict. Raw response: {genai_result.get('raw_response', '')[:200]}")
            return None
        
        # Safely extract all issue flags with defensive defaults
        for issue_key in BASELINE_ISSUE_WEIGHTS.keys():
            # Use .get() with False default, and ensure value is boolean
            value = issues.get(issue_key, False)
            if isinstance(value, bool):
                result[issue_key] = value
            elif isinstance(value, (int, float)) and value in (0, 1):
                result[issue_key] = bool(value)
            else:
                # Invalid type, default to False
                result[issue_key] = False

        # Add has_base64_redirect (not weighted, but tracked)
        value = issues.get("has_base64_redirect", False)
        if isinstance(value, bool):
            result["has_base64_redirect"] = value
        elif isinstance(value, (int, float)) and value in (0, 1):
            result["has_base64_redirect"] = bool(value)
        else:
            result["has_base64_redirect"] = False

        # NOTE: All issues are now detected by LLM only (no regex detection)
        # The LLM now detects all 15 issues including structural blocks:
        # no_subject, no_from, no_header, no_hero, no_body, no_view_online, no_footer,
        # no_first_name, no_offer, no_phone_number, no_unsub_link, has_broken_links,
        # no_utm, no_required_utm, has_base64_redirect

        # Calculate metrics (all issues come from LLM)
        weighted_issues = {k: v for k, v in issues.items() if k in BASELINE_ISSUE_WEIGHTS}
        result["num_issues"] = sum(1 for v in weighted_issues.values() if v)
        result["weighted_severity"] = calculate_weighted_severity(weighted_issues)

        return result

    except Exception as e:
        print(f"Error processing {key}: {e}")
        return None


def load_email_list_from_csv(csv_file: str | Path) -> set[str]:
    """Load email filenames from a CSV file.
    
    Args:
        csv_file: Path to CSV file with email names. Expected format: CSV with 'Email' column.
    
    Returns:
        Set of email filenames (e.g., {'Email_1.eml', 'Email_2.eml'})
    """
    csv_path = Path(csv_file)
    if not csv_path.exists():
        raise FileNotFoundError(f"Email list CSV file not found: {csv_path}")
    
    df = pd.read_csv(csv_path)
    
    # Handle different possible column names
    email_col = None
    for col in ['Email', 'email', 'file_name', 'filename', 'File']:
        if col in df.columns:
            email_col = col
            break
    
    if email_col is None:
        raise ValueError(f"CSV file must contain an 'Email' column. Found columns: {df.columns.tolist()}")
    
    # Get email names and ensure they end with .eml
    email_names = set()
    for email_name in df[email_col].dropna():
        email_name = str(email_name).strip()
        if not email_name.endswith('.eml'):
            email_name += '.eml'
        email_names.add(email_name)
    
    return email_names


def run_genai_detection(
    bucket_name: str, 
    prefix: str, 
    limit: Optional[int] = 50, 
    max_workers: int = 1, 
    prompt_file: str | Path = DEFAULT_PROMPT_FILE,
    email_list_file: Optional[str | Path] = None,
    batch_mode: bool = False,
    resume: bool = False,
    output_dir: Optional[Path] = None,
    single_batch: Optional[str] = None
) -> pd.DataFrame:
    """Run GenAI detection on emails from S3.

    Args:
        bucket_name: S3 bucket name
        prefix: S3 prefix path
        limit: Maximum number of emails to process (ignored if email_list_file is provided)
        max_workers: Number of parallel workers (default: 1)
        prompt_file: Path to the prompt template file (default: detection_prompt.txt)
        email_list_file: Optional path to CSV file with list of email names to process
        batch_mode: If True, process emails by batch folders and save results per batch
        resume: If True, skip already processed batches/emails (requires batch_mode=True)
        output_dir: Directory to save batch results (default: OUTPUT_DIR/reports_results)
        single_batch: If provided, process only this batch (e.g., 'Batch_25'). Results saved in folder named after batch.
    """

    print("=" * 80)
    print("GENAI EMAIL DETECTION USING AWS BEDROCK")
    print("=" * 80)
    print(f"Model: {BEDROCK_MODEL_ID}")
    print(f"Region: {BEDROCK_REGION}")
    
    # Load email list if provided
    email_filter_set = None
    if email_list_file:
        print(f"Email list file: {email_list_file}")
        email_filter_set = load_email_list_from_csv(email_list_file)
        print(f"Loaded {len(email_filter_set)} email names from CSV")
        if limit is None:
            print(f"Processing limit: {len(email_filter_set)} emails (from CSV)")
        else:
            print(f"Processing limit: {min(limit, len(email_filter_set))} emails (from CSV, capped at {limit})")
    else:
        if limit is None:
            print(f"Processing limit: all emails")
        else:
            print(f"Processing limit: {limit} emails")
    
    print(f"Parallel workers: {max_workers}")
    print("=" * 80)

    # Get email files from S3
    all_eml_keys = list_files(bucket_name, prefix, file_extension=".eml", limit=None)
    
    # Filter by email list if provided
    if email_filter_set:
        # Filter to only include emails in the list
        # Match by filename (last part of S3 key)
        eml_keys = [
            key for key in all_eml_keys 
            if key.split('/')[-1] in email_filter_set
        ]
        print(f"Found {len(eml_keys)} matching emails from {len(all_eml_keys)} total emails in S3")
        
        # Apply limit if specified
        if limit is not None and limit > 0:
            eml_keys = eml_keys[:limit]
            print(f"Limited to {len(eml_keys)} emails")
    else:
        # No filtering, use limit as before
        eml_keys = all_eml_keys
        if limit is not None and limit > 0:
            eml_keys = eml_keys[:limit]

    if not eml_keys:
        print("ERROR: No email files found!")
        return pd.DataFrame()

    # Setup batch mode if enabled
    if batch_mode:
        # Setup output directory for batch results
        if output_dir is None:
            if single_batch:
                # For single batch, create folder named after batch
                output_dir = OUTPUT_DIR / single_batch
            else:
                output_dir = OUTPUT_DIR / "reports_results"
        else:
            output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Setup progress tracking
        progress_file = output_dir / "progress.json"
        progress_data = load_progress(progress_file) if resume else {'completed_batches': set(), 'completed_emails': set(), 'last_batch': None, 'last_update': None}
        
        if resume:
            print(f"Resume mode: Found {len(progress_data['completed_batches'])} completed batches, {len(progress_data['completed_emails'])} completed emails")
            if progress_data['last_batch']:
                print(f"Last processed batch: {progress_data['last_batch']}")
        
        # Organize emails by batch
        batches = organize_emails_by_batch(eml_keys)
        print(f"\nFound {len(batches)} batch folders")
        
        # Filter to single batch if specified
        if single_batch:
            if single_batch not in batches:
                print(f"ERROR: Batch '{single_batch}' not found!")
                print(f"Available batches: {sorted(batches.keys())}")
                return pd.DataFrame()
            batches_to_process = {single_batch: batches[single_batch]}
            print(f"Single batch mode: Processing only {single_batch} ({len(batches_to_process[single_batch])} emails)")
        # Filter out completed batches if resuming
        elif resume:
            batches_to_process = {k: v for k, v in batches.items() if k not in progress_data['completed_batches']}
            print(f"  {len(batches) - len(batches_to_process)} batches already completed, {len(batches_to_process)} remaining")
        else:
            batches_to_process = batches
        
        if not batches_to_process:
            print("All batches already processed!")
            return pd.DataFrame()
        
        # Process batches sequentially
        all_results = []
        total_successful = 0
        total_failed = 0
        total_rate_limit = 0
        
        print(f"\nProcessing {len(batches_to_process)} batches with {max_workers} parallel workers per batch...")
        print("=" * 80)
        
        for batch_idx, (batch_name, batch_emails) in enumerate(sorted(batches_to_process.items()), 1):
            print(f"\n[{batch_idx}/{len(batches_to_process)}] Processing {batch_name} ({len(batch_emails)} emails)")
            
            batch_results, successful, failed, rate_limit = process_batch(
                batch_name, batch_emails, bucket_name, max_workers, prompt_file,
                progress_data, progress_file, output_dir, process_single_email
            )
            
            all_results.extend(batch_results)
            total_successful += successful
            total_failed += failed
            total_rate_limit += rate_limit
            
            print(f"  Batch {batch_name} complete: {successful} successful, {failed} failed")
        
        # Create combined DataFrame
        df = pd.DataFrame(all_results) if all_results else pd.DataFrame()
        
        if not df.empty:
            # Save combined results
            combined_output = output_dir / "genai_detection_results_combined.csv"
            save_results(df, str(combined_output))
            print(f"\n✓ Saved combined results to {combined_output.name}")
            
            # Print summary
            print_console_summary(df, total_successful, total_failed, total_rate_limit)
        else:
            print("ERROR: No emails were successfully processed!")
        
        return df
    
    else:
        # Original non-batch processing
        print(f"Found {len(eml_keys)} email files to process")

        # Process emails
        all_results = []
        successful_detections = 0
        failed_detections = 0
        rate_limit_count = 0

        print(f"\nProcessing emails with GenAI (using {max_workers} parallel workers)...")

        # Use parallel processing with ThreadPoolExecutor
        workers = min(max_workers, len(eml_keys))
        with ThreadPoolExecutor(max_workers=workers) as executor:
            # Submit all tasks
            future_to_key = {
                executor.submit(process_single_email, key, bucket_name, prompt_file): key
                for key in eml_keys
            }

            # Process completed tasks with progress bar
            for future in tqdm(
                as_completed(future_to_key),
                total=len(eml_keys),
                desc="Processing emails",
                unit="email",
            ):
                key = future_to_key[future]
                try:
                    result = future.result()
                    if result:
                        all_results.append(result)
                        if result.get("genai_success", False):
                            successful_detections += 1
                        else:
                            failed_detections += 1
                            # Check if failure was due to rate limiting
                            if "rate limit" in str(result.get("genai_error", "")).lower():
                                rate_limit_count += 1
                    else:
                        failed_detections += 1
                except Exception as e:
                    print(f"Error processing {key}: {e}")
                    failed_detections += 1

        # Create DataFrame
        df = pd.DataFrame(all_results)

        if df.empty:
            print("ERROR: No emails were successfully processed!")
            return df

        # Print summary
        print_console_summary(df, successful_detections, failed_detections, rate_limit_count)

        return df


# =============================================================================
# MAIN EXECUTION
# =============================================================================
def main():
    """Main execution function with command line arguments."""
    parser = argparse.ArgumentParser(
        description="Detect problematic emails using AWS Bedrock GenAI"
    )
    parser.add_argument(
        "--limit",
        type=str,
        default=None,
        help="Limit the number of email files to process. Use an integer (e.g., 10) or 'all' to process all files (default: None, process all)",
    )
    parser.add_argument(
        "--bucket",
        type=str,
        default=BUCKET_NAME,
        help=f"S3 bucket name (default: {BUCKET_NAME})",
    )
    parser.add_argument(
        "--prefix", type=str, default=PREFIX, help=f"S3 prefix (default: {PREFIX})"
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(GENAI_DETECTION_CSV),
        help=f"Output CSV file (default: {GENAI_DETECTION_CSV})",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of parallel workers (default: 1 for sequential processing to avoid rate limits, use 2-3 for faster but may hit rate limits)",
    )
    parser.add_argument(
        "--prompt",
        type=str,
        default=DEFAULT_PROMPT_FILE,
        help=f"Path to the prompt template file (default: {DEFAULT_PROMPT_FILE}). Can be relative to script directory or absolute path.",
    )
    parser.add_argument(
        "--email-list",
        type=str,
        default=None,
        help="Path to CSV file containing list of email names to process (CSV should have 'Email' column). If provided, only emails in this list will be processed. Can be relative to script directory or absolute path.",
    )
    parser.add_argument(
        "--batch-mode",
        action="store_true",
        help="Enable batch processing mode. Processes emails by batch folders and saves results per batch. Recommended for large datasets (40k+ emails).",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Resume processing from last checkpoint. Skips already processed batches/emails. Requires --batch-mode. Progress is tracked in reports_results/progress.json",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Run verification check only. Tests S3 access and batch structure without processing emails. Use this before starting a long run.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Output directory for batch results. If not specified: uses 'reports_results/' for batch mode, or batch name folder for single batch mode.",
    )
    parser.add_argument(
        "--single-batch",
        type=str,
        default=None,
        help="Process only a single batch (e.g., 'Batch_25'). Results will be saved in a folder named after the batch. Requires --batch-mode.",
    )

    args = parser.parse_args()

    # Parse limit argument: convert "all" to None, or convert string to int
    limit = None
    if args.limit is not None:
        if args.limit.lower() == "all":
            limit = None
        else:
            try:
                limit = int(args.limit)
            except ValueError:
                print(f"ERROR: --limit must be an integer or 'all', got: {args.limit}")
                return

    # Handle verification mode
    if args.verify:
        success = verify_s3_access(args.bucket, args.prefix, check_all_batches=True)
        if success:
            print("\n✓ Verification passed! Ready to run full processing.")
            print("\nTo start processing, run:")
            print(f"  python {Path(__file__).name} --batch-mode --resume --bucket {args.bucket} --prefix {args.prefix}")
        else:
            print("\n✗ Verification failed! Please check S3 access and configuration.")
        return
    
    # Validate batch mode arguments
    if args.resume and not args.batch_mode:
        print("ERROR: --resume requires --batch-mode")
        return
    
    if args.single_batch and not args.batch_mode:
        print("ERROR: --single-batch requires --batch-mode")
        return
    
    # Resolve email list file path if provided
    email_list_file = None
    if args.email_list:
        email_list_path = Path(args.email_list)
        if not email_list_path.is_absolute():
            # Try relative to script directory first, then current working directory
            email_list_path = OUTPUT_DIR / email_list_path
            if not email_list_path.exists():
                email_list_path = Path(args.email_list)  # Try as-is (current dir)
        email_list_file = email_list_path
    
    # Resolve output directory
    output_dir = None
    if args.output_dir:
        # User-specified output directory takes precedence
        output_dir = Path(args.output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        print(f"Output directory: {output_dir}")
    elif args.single_batch:
        # For single batch mode, create folder named after batch (if no --output-dir specified)
        output_dir = OUTPUT_DIR / args.single_batch
        output_dir.mkdir(parents=True, exist_ok=True)
        print(f"Single batch mode: Results will be saved to {output_dir}")

    # Run detection
    genai_detection_df = run_genai_detection(
        args.bucket, 
        args.prefix, 
        limit, 
        max_workers=args.workers, 
        prompt_file=args.prompt,
        email_list_file=email_list_file,
        batch_mode=args.batch_mode,
        resume=args.resume,
        output_dir=output_dir,
        single_batch=args.single_batch
    )

    if not genai_detection_df.empty:
        # Save results (only if not in batch mode, as batch mode saves per batch)
        if not args.batch_mode:
            save_results(genai_detection_df, args.output)
            generate_genai_summary(genai_detection_df, GENAI_SUMMARY_MD)
        print("\nGenAI detection completed successfully!")
    else:
        print("\nGenAI detection completed with no results.")


if __name__ == "__main__":
    main()
