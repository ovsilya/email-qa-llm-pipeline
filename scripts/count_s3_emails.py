#!/usr/bin/env python3
"""
Quick script to count emails in S3 bucket.
Run this in AWS notebook to check how many .eml files are available.
"""

import boto3
from config import BUCKET_NAME, PREFIX

def count_s3_emails(bucket_name: str, prefix: str):
    """Count .eml files in S3 bucket."""
    s3_client = boto3.client('s3')
    
    print("="*70)
    print("S3 Email File Count")
    print("="*70)
    print(f"Bucket: {bucket_name}")
    print(f"Prefix: {prefix}")
    print("="*70)
    
    count = 0
    total_size = 0
    file_sizes = []
    
    print("\nScanning S3 bucket...")
    
    try:
        paginator = s3_client.get_paginator('list_objects_v2')
        pages = paginator.paginate(Bucket=bucket_name, Prefix=prefix)
        
        for page in pages:
            if 'Contents' in page:
                for obj in page['Contents']:
                    key = obj['Key']
                    if key.endswith('.eml'):
                        count += 1
                        size = obj['Size']
                        total_size += size
                        file_sizes.append(size)
        
        print(f"\n✓ Found {count:,} .eml files")
        
        if count > 0:
            avg_size = total_size / count
            min_size = min(file_sizes)
            max_size = max(file_sizes)
            
            print(f"\nFile Size Statistics:")
            print(f"  Total size: {total_size:,} bytes ({total_size / (1024*1024):.2f} MB)")
            print(f"  Average size: {avg_size:,.0f} bytes ({avg_size / 1024:.2f} KB)")
            print(f"  Min size: {min_size:,} bytes ({min_size / 1024:.2f} KB)")
            print(f"  Max size: {max_size:,} bytes ({max_size / 1024:.2f} KB)")
        
        print("\n" + "="*70)
        return count
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        return 0

if __name__ == "__main__":
    count = count_s3_emails(BUCKET_NAME, PREFIX)
    print(f"\nTotal emails: {count:,}")

