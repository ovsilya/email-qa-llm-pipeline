#!/usr/bin/env python3
"""
Combine all LLM result CSV files from batches into a single CSV file.
Adds 'batch' column before 'file_name' and 'prompt' column at the end.
"""

import pandas as pd
from pathlib import Path
import re
import sys

def get_batch_number(filename):
    """Extract batch number from filename."""
    match = re.search(r'Batch_(\d+)', filename)
    if match:
        return int(match.group(1))
    return None

def get_prompt_label(batch_num):
    """Get prompt label based on batch number.
    
    Note: Some batches may appear in multiple categories.
    Priority order: wrong_offer > correct_offer_wrong_html > modified_html_tracking
    """
    # Define prompt categories (as specified by user)
    # Batches: 1,10,11,12,13 -> "wrong_offer"
    wrong_offer = [1, 10, 11, 12, 13]
    
    # Batches: 14,15,16,17,18,19,2,20,21,22,23,24,25,26,27,28,29,3,30,31,32,33,34 -> "correct offer, wrong HTML"
    correct_offer_wrong_html = [2, 3, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34]
    
    # Batches: 35,36,37,38,39,4,40,48,49,5,50,6,7,8,9 -> "modified HTML tracking"
    modified_html_tracking = [4, 5, 6, 7, 8, 9, 35, 36, 37, 38, 39, 40, 48, 49, 50]
    
    # Check in priority order (first match wins)
    if batch_num in wrong_offer:
        return "wrong_offer"
    elif batch_num in correct_offer_wrong_html:
        return "correct offer, wrong HTML"
    elif batch_num in modified_html_tracking:
        return "modified HTML tracking"
    else:
        return "unknown"

def main():
    # Set up paths
    script_dir = Path(__file__).parent
    project_dir = script_dir.parent
    llm_results_dir = project_dir / 'genai_results_batches_40k' / 'LLM_results'
    output_file = project_dir / 'genai_results_batches_40k' / 'combined_llm_results.csv'
    
    if not llm_results_dir.exists():
        print(f"Error: Directory {llm_results_dir} does not exist")
        return
    
    # Get all CSV files
    csv_files = sorted(llm_results_dir.glob('genai_detection_results_Batch_*.csv'))
    
    if not csv_files:
        print(f"Error: No CSV files found in {llm_results_dir}")
        return
    
    print(f"Found {len(csv_files)} batch files to combine...")
    
    # Read and combine all files
    all_dataframes = []
    
    for csv_file in csv_files:
        batch_num = get_batch_number(csv_file.name)
        if batch_num is None:
            print(f"⚠ Warning: Could not extract batch number from {csv_file.name}, skipping")
            continue
        
        print(f"  Processing {csv_file.name} (Batch {batch_num})...")
        
        try:
            df = pd.read_csv(csv_file)
            
            # Add batch column (before file_name)
            if 'file_name' in df.columns:
                # Insert batch column before file_name
                file_name_idx = df.columns.get_loc('file_name')
                df.insert(file_name_idx, 'batch', batch_num)
            else:
                # If file_name doesn't exist, add batch as first column
                df.insert(0, 'batch', batch_num)
            
            # Add prompt column at the end
            prompt_label = get_prompt_label(batch_num)
            df['prompt'] = prompt_label
            
            all_dataframes.append(df)
            
        except Exception as e:
            print(f"  ✗ Error reading {csv_file.name}: {e}")
            continue
    
    if not all_dataframes:
        print("Error: No valid dataframes to combine")
        return
    
    # Combine all dataframes
    print(f"\nCombining {len(all_dataframes)} dataframes...")
    combined_df = pd.concat(all_dataframes, ignore_index=True)
    
    # Ensure batch column is before file_name (in case file_name was missing in some)
    if 'file_name' in combined_df.columns and 'batch' in combined_df.columns:
        cols = combined_df.columns.tolist()
        if cols.index('batch') > cols.index('file_name'):
            cols.remove('batch')
            file_name_idx = cols.index('file_name')
            cols.insert(file_name_idx, 'batch')
            combined_df = combined_df[cols]
    
    # Ensure prompt is at the end
    if 'prompt' in combined_df.columns:
        cols = combined_df.columns.tolist()
        cols.remove('prompt')
        cols.append('prompt')
        combined_df = combined_df[cols]
    
    # Save combined CSV
    combined_df.to_csv(output_file, index=False)
    
    print(f"\n✓ Combined CSV saved to: {output_file}")
    print(f"  Total rows: {len(combined_df):,}")
    print(f"  Total columns: {len(combined_df.columns)}")
    print(f"  Batches included: {sorted(combined_df['batch'].unique())}")
    
    # Show prompt distribution
    print(f"\nPrompt label distribution:")
    prompt_counts = combined_df['prompt'].value_counts()
    for prompt, count in prompt_counts.items():
        print(f"  {prompt}: {count:,} rows")
    
    # Show column order
    print(f"\nColumn order (first 5 and last 5):")
    cols = combined_df.columns.tolist()
    print(f"  First 5: {cols[:5]}")
    print(f"  Last 5: {cols[-5:]}")

if __name__ == '__main__':
    main()

