#!/usr/bin/env python3
"""
Find the most problematic emails from low-performance batches
that have the biggest mismatches with ground truth.
"""

import pandas as pd
from pathlib import Path

def analyze_batch_mismatches(batch_csv_path, gt_df):
    """Analyze a batch CSV and find emails with mismatches from GT."""
    batch_df = pd.read_csv(batch_csv_path)
    batch_name = Path(batch_csv_path).stem
    
    # Merge with ground truth
    merged = pd.merge(
        batch_df,
        gt_df,
        left_on='file_name',
        right_on='Emails',
        how='inner'
    )
    
    # Handle GT Issues column (None, NaN, or actual issue name)
    merged['gt_has_issue'] = merged['Issues'].apply(
        lambda x: False if (pd.isna(x) or str(x).strip() == '' or str(x).lower() == 'none') else True
    )
    merged['llm_has_issue'] = merged['num_issues'] > 0
    
    # Find mismatches
    # False Positives: LLM says has issues, but GT says no issues
    false_positives = merged[
        (merged['llm_has_issue'] == True) & 
        (merged['gt_has_issue'] == False)
    ].copy()
    
    # False Negatives: GT says has issues, but LLM says no issues
    false_negatives = merged[
        (merged['llm_has_issue'] == False) & 
        (merged['gt_has_issue'] == True)
    ].copy()
    
    # Calculate mismatch severity (number of issues detected by LLM when GT says none)
    false_positives['mismatch_severity'] = false_positives['num_issues']
    
    return {
        'batch_name': batch_name,
        'total_emails': len(merged),
        'false_positives': false_positives,
        'false_negatives': false_negatives,
        'merged': merged
    }

def main():
    # Load ground truth
    print("Loading ground truth...")
    gt_df = pd.read_csv('50kGT_names.csv')
    print(f"Loaded {len(gt_df)} ground truth records")
    
    # Analyze low performance batches (25-34)
    print("\nAnalyzing low performance batches (25-34)...")
    low_batch_results = []
    
    for batch_num in range(25, 35):
        batch_file = f'genai_results_batches/genai_detection_results_Batch_{batch_num}.csv'
        if Path(batch_file).exists():
            print(f"  Processing {Path(batch_file).name}...")
            result = analyze_batch_mismatches(batch_file, gt_df)
            low_batch_results.append(result)
    
    # Find the most problematic emails (false positives with highest num_issues)
    print("\nFinding most problematic emails (false positives with highest issue counts)...")
    all_false_positives = []
    
    for result in low_batch_results:
        if len(result['false_positives']) > 0:
            fp = result['false_positives'].copy()
            fp['batch'] = result['batch_name']
            all_false_positives.append(fp)
    
    if all_false_positives:
        combined_fp = pd.concat(all_false_positives, ignore_index=True)
        
        # Sort by num_issues (descending) to find worst cases
        combined_fp = combined_fp.sort_values('num_issues', ascending=False)
        
        # Get top 20 most problematic
        top_problematic = combined_fp.head(20)
        
        print(f"\nTop 20 most problematic emails (false positives with highest issue counts):")
        print("="*80)
        
        output_emails = []
        for idx, row in top_problematic.iterrows():
            email_name = row['file_name']
            num_issues = row['num_issues']
            batch = row['batch']
            
            # Get which issues were flagged
            issue_flags = []
            issue_cols = ['no_subject', 'no_from', 'no_header', 'no_hero', 'no_body', 
                         'no_view_online', 'no_footer', 'no_first_name', 'no_offer', 
                         'no_phone_number', 'no_unsub_link', 'has_broken_links', 
                         'no_utm', 'no_required_utm']
            
            for col in issue_cols:
                if col in row and row[col] == True:
                    issue_flags.append(col)
            
            print(f"\n{email_name} (Batch: {batch})")
            print(f"  LLM detected {num_issues} issues, but GT says no issues")
            print(f"  Issues flagged: {', '.join(issue_flags)}")
            
            output_emails.append({
                'email_name': email_name,
                'batch': batch,
                'num_issues': num_issues,
                'issues': ', '.join(issue_flags)
            })
        
        # Save to CSV
        output_df = pd.DataFrame(output_emails)
        output_file = 'genai_results_batches/problematic_emails_for_inspection.csv'
        output_df.to_csv(output_file, index=False)
        print(f"\n✓ Saved {len(output_emails)} email names to: {output_file}")
        
        # Also create a simple text file with just email names
        email_names_file = 'genai_results_batches/problematic_emails_list.txt'
        with open(email_names_file, 'w') as f:
            for email_name in output_df['email_name']:
                f.write(f"{email_name}\n")
        print(f"✓ Saved email names list to: {email_names_file}")
        
        # Summary statistics
        print("\n" + "="*80)
        print("SUMMARY STATISTICS")
        print("="*80)
        print(f"Total false positives across batches 25-34: {len(combined_fp)}")
        print(f"Average issues per false positive: {combined_fp['num_issues'].mean():.2f}")
        print(f"Max issues in a single email: {combined_fp['num_issues'].max()}")
        print(f"\nIssue frequency in false positives:")
        for col in issue_cols:
            count = combined_fp[col].sum() if col in combined_fp.columns else 0
            if count > 0:
                pct = (count / len(combined_fp)) * 100
                print(f"  {col}: {count} ({pct:.1f}%)")
    
    # Also compare with a high performance batch for reference
    print("\n" + "="*80)
    print("COMPARISON: High Performance Batch (Batch_1)")
    print("="*80)
    
    high_batch_file = 'genai_results_batches/genai_detection_results_Batch_1.csv'
    if Path(high_batch_file).exists():
        high_result = analyze_batch_mismatches(high_batch_file, gt_df)
        print(f"Batch: {high_result['batch_name']}")
        print(f"Total emails: {high_result['total_emails']}")
        print(f"False positives: {len(high_result['false_positives'])}")
        print(f"False negatives: {len(high_result['false_negatives'])}")
        
        if len(high_result['false_positives']) > 0:
            print(f"Average issues in false positives: {high_result['false_positives']['num_issues'].mean():.2f}")
            print(f"Max issues in false positive: {high_result['false_positives']['num_issues'].max()}")

if __name__ == '__main__':
    main()

