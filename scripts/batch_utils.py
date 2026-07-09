"""
Batch processing utilities for email QA system.

Handles batch processing, progress tracking, and resume capability for large datasets.
"""

import json
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from tqdm import tqdm

from baseline_detection import fetch_file, list_files
from reporting import save_results


def organize_emails_by_batch(eml_keys: list[str]) -> dict[str, list[str]]:
    """Organize email keys by batch folder.
    
    Args:
        eml_keys: List of S3 keys for email files
        
    Returns:
        Dictionary mapping batch names to lists of email keys
        Example: {'Batch_39': ['emails_50k/Batch_39/Email_1.eml', ...], ...}
        
    Note:
        "Batches" refer to S3 folder structure (e.g., Batch_39, Batch_6).
        No special rearrangement - just organizes by existing folder structure.
    """
    batches = {}
    for key in eml_keys:
        # Extract batch name from path like "emails_50k/Batch_XX/Email_1.eml"
        parts = key.split('/')
        batch_name = None
        for i, part in enumerate(parts):
            if part.startswith('Batch_'):
                batch_name = part
                break
        
        if batch_name:
            if batch_name not in batches:
                batches[batch_name] = []
            batches[batch_name].append(key)
        else:
            # If no batch folder found, put in "root" batch
            if 'root' not in batches:
                batches['root'] = []
            batches['root'].append(key)
    
    return batches


def load_progress(progress_file: Path) -> dict:
    """Load progress tracking data from JSON file.
    
    Args:
        progress_file: Path to progress JSON file
        
    Returns:
        Dictionary with progress data: {'completed_batches': set, 'completed_emails': set, 'last_batch': str}
    """
    if progress_file.exists():
        try:
            with open(progress_file, 'r') as f:
                data = json.load(f)
                return {
                    'completed_batches': set(data.get('completed_batches', [])),
                    'completed_emails': set(data.get('completed_emails', [])),
                    'last_batch': data.get('last_batch', None),
                    'last_update': data.get('last_update', None)
                }
        except Exception as e:
            print(f"WARNING: Could not load progress file: {e}")
            return {'completed_batches': set(), 'completed_emails': set(), 'last_batch': None, 'last_update': None}
    return {'completed_batches': set(), 'completed_emails': set(), 'last_batch': None, 'last_update': None}


def save_progress(progress_file: Path, progress_data: dict):
    """Save progress tracking data to JSON file.
    
    Args:
        progress_file: Path to progress JSON file
        progress_data: Dictionary with progress data
    """
    try:
        data = {
            'completed_batches': list(progress_data.get('completed_batches', set())),
            'completed_emails': list(progress_data.get('completed_emails', set())),
            'last_batch': progress_data.get('last_batch', None),
            'last_update': time.strftime('%Y-%m-%d %H:%M:%S')
        }
        with open(progress_file, 'w') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"WARNING: Could not save progress file: {e}")


def verify_s3_access(bucket_name: str, prefix: str, check_all_batches: bool = True) -> bool:
    """Verify S3 access and batch structure before starting long run.
    
    Args:
        bucket_name: S3 bucket name
        prefix: S3 prefix path
        check_all_batches: If True, check all batches. If False, check only a sample (default: True)
        
    Returns:
        True if verification passes, False otherwise
    """
    print("=" * 80)
    print("S3 ACCESS VERIFICATION")
    print("=" * 80)
    print(f"Bucket: {bucket_name}")
    print(f"Prefix: {prefix}")
    print("=" * 80)
    
    try:
        # List ALL emails (no limit) to get complete batch structure
        print("\nScanning S3 for all email files...")
        all_eml_keys = list_files(bucket_name, prefix, file_extension=".eml", limit=None)
        
        if not all_eml_keys:
            print("ERROR: No email files found!")
            return False
        
        print(f"Found {len(all_eml_keys)} total email files")
        
        # Organize by batch
        print("\nOrganizing emails by batch folders...")
        batches = organize_emails_by_batch(all_eml_keys)
        
        if not batches:
            print("ERROR: No batches found!")
            return False
        
        # Sort batches for consistent output
        sorted_batch_names = sorted([b for b in batches.keys() if b != 'root'])
        if 'root' in batches:
            sorted_batch_names.append('root')
        
        print(f"\nFound {len(batches)} batch folders:")
        print("-" * 80)
        
        total_emails = 0
        batch_stats = []
        failed_batches = []
        
        # Check all batches
        for batch_name in sorted_batch_names:
            batch_emails = batches[batch_name]
            batch_count = len(batch_emails)
            total_emails += batch_count
            batch_stats.append((batch_name, batch_count))
            
            # Try to fetch first email in batch to verify access
            if batch_emails:
                try:
                    test_content = fetch_file(bucket_name, batch_emails[0])
                    sample_email = batch_emails[0].split('/')[-1]
                    status = "✓"
                except Exception as e:
                    status = "✗"
                    failed_batches.append((batch_name, str(e)))
                    print(f"  {status} {batch_name}: {batch_count:4d} emails - ✗ FAILED to fetch sample: {e}")
                    continue
            else:
                status = "⚠"
                print(f"  {status} {batch_name}: {batch_count:4d} emails - ⚠ WARNING: Empty batch")
                continue
            
            print(f"  {status} {batch_name}: {batch_count:4d} emails - ✓ Access verified ({sample_email})")
        
        # Summary statistics
        print("-" * 80)
        print(f"\nSUMMARY:")
        print(f"  Total batches: {len(batches)}")
        print(f"  Total emails: {total_emails:,}")
        if batch_stats:
            batch_counts = [count for _, count in batch_stats]
            print(f"  Emails per batch: min={min(batch_counts)}, max={max(batch_counts)}, avg={sum(batch_counts)/len(batch_counts):.1f}")
        
        # Check for issues
        if failed_batches:
            print(f"\n✗ VERIFICATION FAILED: {len(failed_batches)} batch(es) have access issues:")
            for batch_name, error in failed_batches:
                print(f"    - {batch_name}: {error}")
            print("=" * 80)
            return False
        
        # Verify batch structure
        if 'root' in batches:
            root_count = batches['root']
            if len(root_count) > 0:
                print(f"\n⚠ WARNING: Found {len(root_count)} emails in root (not in Batch_XX folders)")
                print("  These will be processed as 'root' batch")
        
        print(f"\n✓ VERIFICATION PASSED: All {len(batches)} batches accessible")
        print(f"  Ready to process {total_emails:,} emails across {len(batches)} batches")
        print("=" * 80)
        return True
        
    except Exception as e:
        print(f"\n✗ ERROR: Verification failed: {e}")
        import traceback
        traceback.print_exc()
        print("=" * 80)
        return False


def process_batch(
    batch_name: str,
    batch_emails: list[str],
    bucket_name: str,
    max_workers: int,
    prompt_file: str | Path,
    progress_data: dict,
    progress_file: Path,
    output_dir: Path,
    process_single_email_func
) -> tuple[list[dict], int, int, int]:
    """Process a single batch of emails.
    
    Args:
        batch_name: Name of the batch folder (e.g., 'Batch_39')
        batch_emails: List of S3 keys for emails in this batch
        bucket_name: S3 bucket name
        max_workers: Number of parallel workers
        prompt_file: Path to prompt template file
        progress_data: Progress tracking dictionary (will be updated)
        progress_file: Path to progress JSON file
        output_dir: Directory to save batch results
        process_single_email_func: Function to process a single email
        
    Returns:
        Tuple of (results_list, successful_count, failed_count, rate_limit_count)
    """
    # Filter out already processed emails
    emails_to_process = [
        key for key in batch_emails
        if key.split('/')[-1] not in progress_data['completed_emails']
    ]
    
    if not emails_to_process:
        print(f"  All emails in {batch_name} already processed, skipping...")
        return [], 0, 0, 0
    
    print(f"  Processing {len(emails_to_process)} emails in {batch_name} ({len(batch_emails) - len(emails_to_process)} already done)")
    
    batch_results = []
    successful_detections = 0
    failed_detections = 0
    rate_limit_count = 0
    
    # Process emails
    workers = min(max_workers, len(emails_to_process))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_key = {
            executor.submit(process_single_email_func, key, bucket_name, prompt_file): key
            for key in emails_to_process
        }
        
        for future in tqdm(
            as_completed(future_to_key),
            total=len(emails_to_process),
            desc=f"  {batch_name}",
            unit="email",
            leave=False
        ):
            key = future_to_key[future]
            try:
                result = future.result()
                if result:
                    batch_results.append(result)
                    email_name = key.split('/')[-1]
                    progress_data['completed_emails'].add(email_name)
                    
                    if result.get("genai_success", False):
                        successful_detections += 1
                    else:
                        failed_detections += 1
                        if "rate limit" in str(result.get("genai_error", "")).lower():
                            rate_limit_count += 1
                else:
                    failed_detections += 1
            except Exception as e:
                print(f"    Error processing {key}: {e}")
                failed_detections += 1
    
    # Save batch results to CSV
    if batch_results:
        batch_df = pd.DataFrame(batch_results)
        batch_output_file = output_dir / f"genai_detection_results_{batch_name}.csv"
        save_results(batch_df, str(batch_output_file))
        print(f"  ✓ Saved batch results to {batch_output_file.name}")
    
    # Update progress
    progress_data['completed_batches'].add(batch_name)
    progress_data['last_batch'] = batch_name
    save_progress(progress_file, progress_data)
    
    return batch_results, successful_detections, failed_detections, rate_limit_count

