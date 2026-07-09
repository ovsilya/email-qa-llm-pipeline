#!/usr/bin/env python3
"""
Script to count emails in S3 bucket and verify against ground truth CSV.
Checks if emails from CSV exist in S3 bucket and adds 'missing_in_s3' column.

Supports:
- 50k dataset: s3://email-qa-data/emails_50k/ (with subfolders)
- 10k dataset: s3://email-qa-data/emails_10k/test_set/
"""

import boto3
import pandas as pd
from collections import defaultdict
from pathlib import Path

# Configuration - adjust if needed
BUCKET_NAME = "email-qa-data"

# Dataset configuration - uncomment the dataset you want to use:
# For 50k dataset:
# PREFIX = "emails_50k/"  # Base prefix - will check all subfolders
# GT_CSV_FILE = "50kGT_names.csv"  # Ground truth CSV file

# For 10k dataset:
PREFIX = "emails_10k/test_set/"  # Base prefix
GT_CSV_FILE = "10kGT.csv"  # Ground truth CSV file

def get_s3_email_set(s3_client, bucket_name, prefix):
    """Get set of all email filenames in S3 bucket."""
    print(f"Scanning S3 bucket: s3://{bucket_name}/{prefix}")
    s3_emails = set()
    subfolder_counts = defaultdict(int)
    
    try:
        paginator = s3_client.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=bucket_name, Prefix=prefix):
            if 'Contents' in page:
                for obj in page['Contents']:
                    key = obj['Key']
                    if key.endswith('.eml'):
                        # Extract just the filename
                        filename = key.split('/')[-1]
                        s3_emails.add(filename)
                        
                        # Count by subfolder
                        if '/' in key[len(prefix):]:
                            subfolder = key[len(prefix):].split('/')[0]
                        else:
                            subfolder = "(root)"
                        subfolder_counts[subfolder] += 1
        
        return s3_emails, subfolder_counts
    except Exception as e:
        print(f"Error scanning S3: {e}")
        return set(), {}

def load_gt_emails(csv_file):
    """Load email names from ground truth CSV and return DataFrame."""
    try:
        df = pd.read_csv(csv_file)
        
        # Try to find email column (common names)
        email_col = None
        for col in ['Emails', 'Email', 'email', 'file_name', 'filename', 'File', 'file']:
            if col in df.columns:
                email_col = col
                break
        
        if email_col is None:
            raise ValueError(f"CSV must contain an email column. Found: {df.columns.tolist()}")
        
        # Get email names and ensure they end with .eml
        gt_emails = set()
        for email_name in df[email_col].dropna():
            email_name = str(email_name).strip()
            if not email_name.endswith('.eml'):
                email_name += '.eml'
            gt_emails.add(email_name)
        
        return df, gt_emails, email_col
    except Exception as e:
        print(f"Error loading CSV: {e}")
        return None, set(), None

def verify_emails():
    """Main function to verify emails in S3 against ground truth and add missing_in_s3 column."""
    s3_client = boto3.client('s3')
    
    print("="*80)
    print("S3 Email Verification Against Ground Truth")
    print("="*80)
    print(f"Bucket: {BUCKET_NAME}")
    print(f"Prefix: {PREFIX}")
    print(f"Ground Truth CSV: {GT_CSV_FILE}")
    print("="*80)
    
    # Step 1: Load ground truth emails
    print(f"\n[1/4] Loading ground truth emails from {GT_CSV_FILE}...")
    df, gt_emails, email_col = load_gt_emails(GT_CSV_FILE)
    if df is None:
        print("✗ Failed to load CSV file")
        return None
    print(f"✓ Loaded {len(gt_emails):,} emails from CSV (column: '{email_col}')")
    print(f"  Total rows in CSV: {len(df):,}")
    
    # Step 2: Scan S3 bucket
    print(f"\n[2/4] Scanning S3 bucket...")
    s3_emails, subfolder_counts = get_s3_email_set(s3_client, BUCKET_NAME, PREFIX)
    print(f"✓ Found {len(s3_emails):,} .eml files in S3")
    
    # Step 3: Compare and add missing_in_s3 column
    print(f"\n[3/4] Comparing ground truth with S3 and adding 'missing_in_s3' column...")
    existing_emails = gt_emails & s3_emails
    missing_emails = gt_emails - s3_emails
    extra_emails = s3_emails - gt_emails
    
    # Add missing_in_s3 column
    # Normalize email names in the DataFrame for comparison
    def normalize_email(email_str):
        """Normalize email name for comparison."""
        if pd.isna(email_str):
            return None
        email_str = str(email_str).strip()
        if not email_str.endswith('.eml'):
            email_str += '.eml'
        return email_str
    
    df['normalized_email'] = df[email_col].apply(normalize_email)
    df['missing_in_s3'] = ~df['normalized_email'].isin(s3_emails)
    # Drop the temporary normalized_email column
    df = df.drop('normalized_email', axis=1)
    
    # Print results
    print("\n" + "="*80)
    print("VERIFICATION RESULTS")
    print("="*80)
    
    print(f"\nGround Truth (CSV):")
    print(f"  Total emails in CSV: {len(gt_emails):,}")
    
    print(f"\nS3 Bucket:")
    print(f"  Total emails in S3: {len(s3_emails):,}")
    print(f"\n  Breakdown by subfolder:")
    for subfolder, count in sorted(subfolder_counts.items(), key=lambda x: x[1], reverse=True):
        percentage = (count / len(s3_emails) * 100) if len(s3_emails) > 0 else 0
        print(f"    {subfolder:50s} {count:>8,} files ({percentage:>5.1f}%)")
    
    print(f"\nComparison:")
    print(f"  ✓ Emails in CSV AND S3 (existing): {len(existing_emails):,} ({len(existing_emails)/len(gt_emails)*100:.1f}%)")
    print(f"  ✗ Emails in CSV but NOT in S3 (missing): {len(missing_emails):,} ({len(missing_emails)/len(gt_emails)*100:.1f}%)")
    print(f"  ⚠ Emails in S3 but NOT in CSV (extra): {len(extra_emails):,}")
    
    # Show statistics from DataFrame
    missing_count = df['missing_in_s3'].sum()
    existing_count = (~df['missing_in_s3']).sum()
    print(f"\n  DataFrame statistics:")
    print(f"    missing_in_s3 = TRUE:  {missing_count:,} rows")
    print(f"    missing_in_s3 = FALSE: {existing_count:,} rows")
    
    # Show sample missing emails
    if missing_emails:
        print(f"\n  Sample missing emails (first 10):")
        for email in sorted(list(missing_emails))[:10]:
            print(f"    - {email}")
        if len(missing_emails) > 10:
            print(f"    ... and {len(missing_emails) - 10} more")
    
    # Show sample extra emails
    if extra_emails:
        print(f"\n  Sample extra emails in S3 (first 10):")
        for email in sorted(list(extra_emails))[:10]:
            print(f"    - {email}")
        if len(extra_emails) > 10:
            print(f"    ... and {len(extra_emails) - 10} more")
    
    print("\n" + "="*80)
    
    # Step 4: Save updated CSV
    print(f"\n[4/4] Saving updated CSV with 'missing_in_s3' column...")
    df.to_csv(GT_CSV_FILE, index=False)
    print(f"✓ Saved updated CSV to: {GT_CSV_FILE}")
    print(f"  Added column 'missing_in_s3' with {missing_count:,} TRUE and {existing_count:,} FALSE values")
    
    # Summary
    match_percentage = (len(existing_emails) / len(gt_emails) * 100) if len(gt_emails) > 0 else 0
    print(f"\nSUMMARY:")
    print(f"  Match rate: {match_percentage:.1f}% ({len(existing_emails):,}/{len(gt_emails):,})")
    
    if len(missing_emails) == 0:
        print(f"  ✓ Perfect match! All CSV emails exist in S3.")
    else:
        print(f"  ⚠ {len(missing_emails):,} emails from CSV are missing in S3.")
    
    if len(extra_emails) > 0:
        print(f"  ℹ S3 contains {len(extra_emails):,} additional emails not in CSV.")
    
    print("="*80)
    
    return {
        'gt_total': len(gt_emails),
        's3_total': len(s3_emails),
        'existing': len(existing_emails),
        'missing': len(missing_emails),
        'extra': len(extra_emails),
        'match_rate': match_percentage,
        'missing_list': sorted(list(missing_emails)),
        'extra_list': sorted(list(extra_emails)),
        'dataframe': df
    }

if __name__ == "__main__":
    results = verify_emails()

