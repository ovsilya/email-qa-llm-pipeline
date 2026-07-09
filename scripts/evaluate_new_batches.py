#!/usr/bin/env python3
"""
Evaluate new batches that don't have GT comparison reports yet.
Uses the existing compare_results_with_gt.py script and updates the summary table.
"""

import subprocess
import sys
from pathlib import Path
import re
from collections import defaultdict
import glob

def find_missing_batches():
    """Find batches that have LLM results but no evaluation reports."""
    base_dir = Path('genai_results_batches_40k')
    llm_dir = base_dir / 'LLM_results'
    eval_dir = base_dir / 'LLM_vs_GT'
    
    # Get all LLM result files
    llm_files = sorted([f.stem.replace('genai_detection_results_', '') for f in llm_dir.glob('*.csv')])
    
    # Get all evaluated batches
    eval_files = sorted([f.name for f in eval_dir.glob('*.txt')])
    eval_batches = set()
    for f in eval_files:
        m = re.search(r'Batch_(\d+)', f)
        if m:
            eval_batches.add(f'Batch_{m.group(1)}')
    
    # Find missing
    missing = [b for b in llm_files if b not in eval_batches]
    
    return sorted(missing, key=lambda x: int(re.search(r'(\d+)', x).group(1)) if re.search(r'(\d+)', x) else 0)

def main():
    base_dir = Path('genai_results_batches_40k')
    llm_dir = base_dir / 'LLM_results'
    eval_dir = base_dir / 'LLM_vs_GT'
    
    # Find GT file
    project_root = Path(__file__).parent.parent
    gt_files = list(project_root.glob('*GT*.csv'))
    if not gt_files:
        print("Error: Could not find GT CSV file")
        print("Looking for files matching *GT*.csv in project root")
        return
    
    gt_csv_path = gt_files[0]
    print(f"Using GT file: {gt_csv_path}")
    
    # Find missing batches
    missing_batches = find_missing_batches()
    
    if not missing_batches:
        print("✓ No missing batches found. All batches have been evaluated.")
        print("\nUpdating summary table with all existing reports...")
        update_summary_table()
        return
    
    print(f"\nFound {len(missing_batches)} batches that need evaluation:")
    for batch in missing_batches:
        print(f"  - {batch}")
    
    print(f"\nStarting evaluation using existing compare_results_with_gt.py script...")
    print(f"  Batch directory: {llm_dir}")
    print(f"  GT file: {gt_csv_path}")
    print(f"  Reports directory: {eval_dir}\n")
    
    # Run the existing comparison script
    script_dir = Path(__file__).parent
    compare_script = script_dir / 'compare_results_with_gt.py'
    
    # Change to project root
    import os
    project_root = script_dir.parent
    os.chdir(project_root)
    
    # Run the comparison script with the new directories
    # Note: This will process ALL CSV files in the directory, but that's fine
    # since it will create/update reports for all batches
    result = subprocess.run([
        sys.executable,
        str(compare_script),
        '--batch',
        str(llm_dir),
        str(gt_csv_path),
        str(eval_dir)
    ])
    
    if result.returncode != 0:
        print(f"\n✗ Error: Comparison script failed with exit code {result.returncode}")
        return
    
    print(f"\n{'='*60}")
    print("✓ Evaluation complete!")
    print(f"{'='*60}")
    
    # Now update the summary table
    print("\nUpdating summary table...")
    update_summary_table()

def update_summary_table():
    """Update the batch_results_summary.csv with all available reports."""
    from generate_batch_summary import parse_report_file
    import pandas as pd
    from pathlib import Path
    import re
    from collections import defaultdict
    import glob
    
    base_dir = Path('genai_results_batches_40k')
    eval_dir = base_dir / 'LLM_vs_GT'
    output_file = base_dir / 'batch_results_summary.csv'
    
    # Get latest report for each batch (adapted from generate_batch_summary.py)
    report_files = glob.glob(str(eval_dir / 'GT_vs_LLM_genai_detection_results_Batch_*.txt'))
    
    # Group by batch number
    batch_reports = defaultdict(list)
    for report_file in report_files:
        match = re.search(r'Batch_(\d+)_', report_file)
        if match:
            batch_num = int(match.group(1))
            batch_reports[batch_num].append(report_file)
    
    # Get the most recent file for each batch (by filename timestamp)
    latest_reports = {}
    for batch_num, files in batch_reports.items():
        # Sort by filename (which includes timestamp) and take the last one
        latest_reports[batch_num] = sorted(files)[-1]
    
    print(f"Found {len(latest_reports)} batches")
    
    # Parse all reports
    all_results = []
    for batch_num in sorted(latest_reports.keys()):
        report_path = latest_reports[batch_num]
        print(f"Parsing Batch_{batch_num}...")
        results = parse_report_file(report_path)
        if results:
            all_results.append(results)
    
    if not all_results:
        print("Error: No valid reports found")
        return
    
    # Create DataFrame
    df = pd.DataFrame(all_results)
    
    # Reorder columns
    issue_columns = []
    for issue in ['RemoveHeader', 'WrongFrom', 'NoUnsub', 'BrokenLink', 'RemoveFooter']:
        issue_columns.extend([f'{issue}_precision', f'{issue}_recall'])
    
    column_order = ['batch', 'total_emails', 'emails_in_gt'] + issue_columns + ['overall_accuracy']
    column_order = [col for col in column_order if col in df.columns]
    df = df[column_order]
    
    # Sort by batch number
    df['batch_num'] = df['batch'].str.extract(r'Batch_(\d+)').astype(int)
    df = df.sort_values('batch_num').drop('batch_num', axis=1)
    
    # Save to CSV
    df.to_csv(output_file, index=False)
    print(f"\n✓ Summary saved to: {output_file}")
    print(f"  Total batches: {len(df)}")
    print(f"  Total emails processed: {df['total_emails'].sum():,}")
    
    # Display summary statistics
    print("\nSummary Statistics:")
    print(f"  Average Overall Accuracy: {df['overall_accuracy'].mean():.2f}%")
    print(f"  Min Overall Accuracy: {df['overall_accuracy'].min():.2f}%")
    print(f"  Max Overall Accuracy: {df['overall_accuracy'].max():.2f}%")

if __name__ == '__main__':
    main()

