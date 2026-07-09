#!/usr/bin/env python3
"""
Generate a summary CSV table from all batch comparison reports.
Each row represents a batch, columns show issue accuracies and overall metrics.
"""

import re
import pandas as pd
from pathlib import Path
from collections import defaultdict
import glob

def parse_report_file(report_path):
    """Parse a single report file and extract metrics."""
    with open(report_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    results = {}
    
    # Extract batch name
    batch_match = re.search(r'Batch: (genai_detection_results_Batch_\d+)', content)
    if batch_match:
        results['batch'] = batch_match.group(1)
    else:
        # Fallback: extract from filename
        batch_match = re.search(r'Batch_(\d+)', str(report_path))
        if batch_match:
            results['batch'] = f'Batch_{batch_match.group(1)}'
        else:
            return None
    
    # Extract GenAI results count
    genai_match = re.search(r'GenAI results: (\d+) rows', content)
    if genai_match:
        results['total_emails'] = int(genai_match.group(1))
    else:
        results['total_emails'] = None
    
    # Extract merged dataset count
    merged_match = re.search(r'Merged dataset: (\d+) rows', content)
    if merged_match:
        results['emails_in_gt'] = int(merged_match.group(1))
    else:
        results['emails_in_gt'] = None
    
    # Extract overall accuracy
    accuracy_match = re.search(r'Overall accuracy: ([\d.]+)%', content)
    if accuracy_match:
        results['overall_accuracy'] = float(accuracy_match.group(1))
    else:
        results['overall_accuracy'] = None
    
    # Issue mappings (GT name -> column name, excluding NoUTM)
    issue_mappings = {
        'RemoveHeader': 'no_header',
        'WrongFrom': 'no_from',
        'NoUnsub': 'no_unsub_link',
        'BrokenLink': 'has_broken_links',
        'RemoveFooter': 'no_footer',
    }
    
    # Extract precision and recall for each issue
    for gt_issue, genai_col in issue_mappings.items():
        # Find the section for this issue
        issue_section = re.search(
            rf'{re.escape(gt_issue)} \(GT\) vs {re.escape(genai_col)} \(GenAI\):.*?'
            rf'Precision: ([\d.]+|N/A)%?.*?'
            rf'Recall: ([\d.]+|N/A)%?',
            content,
            re.DOTALL
        )
        
        if issue_section:
            precision_str = re.search(rf'Precision: ([\d.]+|N/A)%?', issue_section.group(0))
            recall_str = re.search(rf'Recall: ([\d.]+|N/A)%?', issue_section.group(0))
            
            if precision_str and precision_str.group(1) != 'N/A':
                results[f'{gt_issue}_precision'] = float(precision_str.group(1))
            else:
                results[f'{gt_issue}_precision'] = None
            
            if recall_str and recall_str.group(1) != 'N/A':
                results[f'{gt_issue}_recall'] = float(recall_str.group(1))
            else:
                results[f'{gt_issue}_recall'] = None
        else:
            results[f'{gt_issue}_precision'] = None
            results[f'{gt_issue}_recall'] = None
    
    return results

def get_latest_reports(reports_dir):
    """Get the most recent report file for each batch."""
    report_files = glob.glob(str(reports_dir / 'GT_vs_LLM_genai_detection_results_Batch_*.txt'))
    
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
    
    return latest_reports

def main():
    # Set up paths
    script_dir = Path(__file__).parent
    project_dir = script_dir.parent
    reports_dir = project_dir / 'genai_results_batches'
    output_file = reports_dir / 'batch_results_summary.csv'
    
    if not reports_dir.exists():
        print(f"Error: Directory {reports_dir} does not exist")
        return
    
    # Get latest report for each batch
    print("Finding latest reports for each batch...")
    latest_reports = get_latest_reports(reports_dir)
    print(f"Found {len(latest_reports)} batches")
    
    # Parse all reports
    all_results = []
    for batch_num in sorted(latest_reports.keys()):
        report_path = latest_reports[batch_num]
        print(f"Parsing {Path(report_path).name}...")
        results = parse_report_file(report_path)
        if results:
            all_results.append(results)
    
    if not all_results:
        print("Error: No valid reports found")
        return
    
    # Create DataFrame
    df = pd.DataFrame(all_results)
    
    # Reorder columns: batch, total_emails, emails_in_gt, then issues, then overall_accuracy
    issue_columns = []
    for issue in ['RemoveHeader', 'WrongFrom', 'NoUnsub', 'BrokenLink', 'RemoveFooter']:
        issue_columns.extend([f'{issue}_precision', f'{issue}_recall'])
    
    column_order = ['batch', 'total_emails', 'emails_in_gt'] + issue_columns + ['overall_accuracy']
    
    # Only include columns that exist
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

