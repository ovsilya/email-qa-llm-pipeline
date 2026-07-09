#!/usr/bin/env python3
"""
Compare genai detection results with ground truth (GT).
Calculate accuracy metrics for identifying emails with no issues.
Supports batch processing of multiple CSV files.
"""

import pandas as pd
import sys
import os
from datetime import datetime
from pathlib import Path
import glob

# Add parent directory to path to import config if needed
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class TeeOutput:
    """Class to write to both console and file."""
    def __init__(self, file_path, suppress_console=False):
        self.terminal = sys.stdout
        self.file = open(file_path, 'w', encoding='utf-8')
        self.suppress_console = suppress_console
    
    def write(self, message):
        if not self.suppress_console:
            self.terminal.write(message)
        self.file.write(message)
    
    def flush(self):
        if not self.suppress_console:
            self.terminal.flush()
        self.file.flush()
    
    def close(self):
        self.file.close()

def compare_results(genai_csv_file='genai_detection_results_v3_9539.csv', gt_csv_file='GT.csv', suppress_output=False):
    """Compare genai detection results with ground truth.
    
    Args:
        genai_csv_file: Path to the GenAI detection results CSV file
        gt_csv_file: Path to the ground truth CSV file
    """
    
    # Load the CSV files
    # Note: pandas reads "None" as NaN, so we need to handle this
    print(f"Loading CSV files...")
    print(f"  GenAI results file: {genai_csv_file}")
    print(f"  Ground truth file: {gt_csv_file}")
    genai_df = pd.read_csv(genai_csv_file)
    gt_df = pd.read_csv(gt_csv_file, na_filter=False)  # Don't convert "None" to NaN
    
    print(f"GenAI results: {len(genai_df)} rows")
    print(f"Ground truth: {len(gt_df)} rows")
    
    # Display column names
    print(f"\nGenAI columns: {list(genai_df.columns)}")
    print(f"GT columns: {list(gt_df.columns)}")
    
    # Join the tables by file_name (genai) and Emails (GT)
    # Note: 50kGT_names.csv uses 'Emails' column, not 'Email'
    gt_email_col = 'Emails' if 'Emails' in gt_df.columns else 'Email'
    gt_issue_col = 'Issues' if 'Issues' in gt_df.columns else 'Issue'
    
    print("\nJoining tables by file_name and Emails...")
    merged_df = pd.merge(
        genai_df,
        gt_df,
        left_on='file_name',
        right_on=gt_email_col,
        how='inner'
    )
    
    print(f"Merged dataset: {len(merged_df)} rows")
    
    # Check for emails that exist in one but not the other
    genai_only = set(genai_df['file_name']) - set(gt_df[gt_email_col])
    gt_only = set(gt_df[gt_email_col]) - set(genai_df['file_name'])
    
    if genai_only:
        print(f"\nEmails in GenAI but not in GT: {len(genai_only)}")
        print(f"Sample: {list(genai_only)[:5]}")
    
    if gt_only:
        print(f"\nEmails in GT but not in GenAI: {len(gt_only)}")
        print(f"Sample: {list(gt_only)[:5]}")
    
    # Calculate the main metric: emails correctly identified as having no issues
    # num_issues = 0 should match Issue = None
    print("\n" + "="*60)
    print("ANALYSIS: Correctly Identified No-Issue Emails")
    print("="*60)
    
    # Emails with no issues in GenAI (num_issues = 0)
    genai_no_issues = merged_df[merged_df['num_issues'] == 0]
    print(f"\nEmails with num_issues = 0 in GenAI: {len(genai_no_issues)}")
    
    # Emails with no issues in GT (Issues = None or empty string)
    # Handle both "None" string and potential NaN values
    gt_no_issues = merged_df[
        (merged_df[gt_issue_col] == 'None') | 
        (merged_df[gt_issue_col].isna()) | 
        (merged_df[gt_issue_col] == '')
    ]
    print(f"Emails with Issues = None in GT: {len(gt_no_issues)}")
    
    # Correctly identified: num_issues = 0 AND Issues = None
    correctly_identified = merged_df[
        (merged_df['num_issues'] == 0) & 
        ((merged_df[gt_issue_col] == 'None') | 
         (merged_df[gt_issue_col].isna()) | 
         (merged_df[gt_issue_col] == ''))
    ]
    print(f"\n✓ Correctly identified (num_issues=0 AND Issues=None): {len(correctly_identified)}")
    
    # False positives: num_issues = 0 but Issues != None
    false_positives = merged_df[
        (merged_df['num_issues'] == 0) & 
        (merged_df[gt_issue_col] != 'None') & 
        (merged_df[gt_issue_col].notna()) & 
        (merged_df[gt_issue_col] != '')
    ]
    print(f"✗ False positives (num_issues=0 but Issues!=None): {len(false_positives)}")
    
    # False negatives: num_issues != 0 but Issues = None
    false_negatives = merged_df[
        (merged_df['num_issues'] != 0) & 
        ((merged_df[gt_issue_col] == 'None') | 
         (merged_df[gt_issue_col].isna()) | 
         (merged_df[gt_issue_col] == ''))
    ]
    print(f"✗ False negatives (num_issues!=0 but Issues=None): {len(false_negatives)}")
    
    # True positives: num_issues != 0 and Issues != None
    true_positives = merged_df[
        (merged_df['num_issues'] != 0) & 
        (merged_df[gt_issue_col] != 'None') & 
        (merged_df[gt_issue_col].notna()) & 
        (merged_df[gt_issue_col] != '')
    ]
    print(f"✓ True positives (num_issues!=0 AND Issues!=None): {len(true_positives)}")
    
    # Calculate accuracy metrics
    print("\n" + "="*60)
    print("ACCURACY METRICS")
    print("="*60)
    
    total = len(merged_df)
    correct = len(correctly_identified) + len(true_positives)
    accuracy = (correct / total * 100) if total > 0 else 0
    
    print(f"\nTotal emails compared: {total}")
    print(f"Correct predictions: {correct}")
    print(f"Overall accuracy: {accuracy:.2f}%")
    
    # Precision and Recall for "no issues" class
    if len(genai_no_issues) > 0:
        precision_no_issues = len(correctly_identified) / len(genai_no_issues) * 100
        print(f"\nPrecision (no issues): {precision_no_issues:.2f}%")
        print(f"  (Of {len(genai_no_issues)} predicted as no-issues, {len(correctly_identified)} were correct)")
    
    if len(gt_no_issues) > 0:
        recall_no_issues = len(correctly_identified) / len(gt_no_issues) * 100
        print(f"\nRecall (no issues): {recall_no_issues:.2f}%")
        print(f"  (Of {len(gt_no_issues)} actual no-issues, {len(correctly_identified)} were found)")
    
    # Issue type breakdown
    print("\n" + "="*60)
    print("ISSUE TYPE BREAKDOWN IN GT")
    print("="*60)
    issue_counts = merged_df[gt_issue_col].value_counts()
    print(issue_counts)
    
    # Compare specific issue types: GT vs GenAI
    print("\n" + "="*60)
    print("ISSUE-SPECIFIC COMPARISONS: GT vs GenAI")
    print("="*60)
    
    # Define issue mappings: (GT_issue_name, GenAI_column_name)
    issue_mappings = [
        ('RemoveHeader', 'no_header'),
        ('WrongFrom', 'no_from'),
        ('NoUnsub', 'no_unsub_link'),
        ('BrokenLink', 'has_broken_links'),
        ('RemoveFooter', 'no_footer'),
        ('NoUTM', 'no_utm'),
    ]
    
    for gt_issue, genai_column in issue_mappings:
        print(f"\n{gt_issue} (GT) vs {genai_column} (GenAI):")
        print("-" * 60)
        
        # True Positives: GT has issue AND GenAI flag is True
        tp = merged_df[
            (merged_df[gt_issue_col] == gt_issue) & 
            (merged_df[genai_column] == True)
        ]
        
        # False Positives: GenAI flag is True but GT doesn't have this issue
        # (GT has None or a different issue type)
        fp = merged_df[
            (merged_df[genai_column] == True) & 
            (merged_df[gt_issue_col] != gt_issue)
        ]
        
        # False Negatives: GT has issue but GenAI flag is False
        fn = merged_df[
            (merged_df[gt_issue_col] == gt_issue) & 
            (merged_df[genai_column] == False)
        ]
        
        # True Negatives: GT doesn't have issue AND GenAI flag is False
        tn = merged_df[
            (merged_df[gt_issue_col] != gt_issue) &
            (merged_df[genai_column] == False)
        ]
        
        print(f"  True Positives: {len(tp)}")
        print(f"  False Positives: {len(fp)}")
        print(f"  False Negatives: {len(fn)}")
        print(f"  True Negatives: {len(tn)}")
        
        # Calculate Precision and Recall
        predicted_positive = len(tp) + len(fp)
        actual_positive = len(tp) + len(fn)
        
        if predicted_positive > 0:
            precision = len(tp) / predicted_positive * 100
            print(f"  Precision: {precision:.2f}%")
            print(f"    (Of {predicted_positive} predicted as {gt_issue}, {len(tp)} were correct)")
        else:
            print(f"  Precision: N/A (no predictions)")
        
        if actual_positive > 0:
            recall = len(tp) / actual_positive * 100
            print(f"  Recall: {recall:.2f}%")
            print(f"    (Of {actual_positive} actual {gt_issue}, {len(tp)} were found)")
        else:
            print(f"  Recall: N/A (no actual cases)")
    
    return merged_df, correctly_identified, accuracy

if __name__ == '__main__':
    # Change to the directory containing the CSV files
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.dirname(script_dir)
    os.chdir(project_dir)
    
    # Check if batch mode (process all files in genai_results_batches/)
    batch_mode = len(sys.argv) > 1 and sys.argv[1] == '--batch'
    
    if batch_mode:
        # Parse arguments: --batch [batch_dir] [gt_file] [reports_dir]
        # Usage: python compare_results_with_gt.py --batch <batch_dir> <gt_file> <reports_dir>
        # Default: genai_results_batches, 50kGT_names.csv, reports_results
        
        if len(sys.argv) >= 3:
            batch_dir = Path(sys.argv[2])
        else:
            batch_dir = Path('genai_results_batches')
        
        if len(sys.argv) >= 4:
            gt_csv_file = sys.argv[3]
        else:
            gt_csv_file = '50kGT_names.csv'
        
        if len(sys.argv) >= 5:
            reports_dir = Path(sys.argv[4])
        else:
            reports_dir = Path('reports_results')
        
        if not batch_dir.exists():
            print(f"Error: Directory {batch_dir} does not exist")
            sys.exit(1)
        
        # Get all CSV files in batch directory
        batch_files = sorted(glob.glob(str(batch_dir / '*.csv')))
        if not batch_files:
            print(f"Error: No CSV files found in {batch_dir}")
            sys.exit(1)
        
        if not Path(gt_csv_file).exists():
            print(f"Error: Ground truth file {gt_csv_file} does not exist")
            sys.exit(1)
        
        print(f"Batch directory: {batch_dir}")
        print(f"GT file: {gt_csv_file}")
        print(f"Reports directory: {reports_dir}")
        print(f"Found {len(batch_files)} batch files\n")
        
        # Process each batch and collect accuracies
        accuracies = []
        reports_dir.mkdir(exist_ok=True, parents=True)
        
        for batch_file in batch_files:
            batch_name = Path(batch_file).stem
            print(f"Processing {batch_name}...", end=' ', flush=True)
            
            # Generate report filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            report_filename = reports_dir / f'GT_vs_LLM_{batch_name}_{timestamp}.txt'
            
            # Redirect output to file only (suppress console)
            tee = TeeOutput(report_filename, suppress_console=True)
            sys.stdout = tee
            
            try:
                print("="*60)
                print(f"GENAI DETECTION RESULTS vs GROUND TRUTH COMPARISON")
                print(f"Batch: {batch_name}")
                print("="*60)
                print(f"Report generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
                print()
                
                merged_df, correctly_identified, accuracy = compare_results(batch_file, gt_csv_file, suppress_output=True)
                
                print("\n" + "="*60)
                print("SUMMARY")
                print("="*60)
                print(f"Number of emails correctly identified as having no issues: {len(correctly_identified)}")
                print(f"Overall accuracy: {accuracy:.2f}%")
                
            except Exception as e:
                print(f"\nError processing {batch_name}: {e}")
                accuracy = None
            finally:
                # Restore stdout and close file
                sys.stdout = tee.terminal
                tee.close()
            
            if accuracy is not None:
                accuracies.append(accuracy)
                print(f"✓ {accuracy:.2f}%")
            else:
                print(f"✗ Failed")
        
        # Calculate and display average accuracy
        if accuracies:
            avg_accuracy = sum(accuracies) / len(accuracies)
            print(f"\n{'='*60}")
            print(f"Average Accuracy Across All Batches: {avg_accuracy:.2f}%")
            print(f"Processed {len(accuracies)} batches")
            print(f"{'='*60}")
        else:
            print("\nError: No batches processed successfully")
    
    else:
        # Single file mode (original behavior)
        # Get input file from command line argument, or use default
        if len(sys.argv) > 1:
            genai_csv_file = sys.argv[1]
        else:
            # Default to the new results file
            genai_csv_file = 'reports_results/genai_detection_results_v4_with_issues.csv'
        
        # GT file can be in root or specified
        if len(sys.argv) > 2:
            gt_csv_file = sys.argv[2]
        else:
            gt_csv_file = 'GT.csv'
        
        # Generate report filename with timestamp and input file name
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        # Extract base name without extension for report filename
        base_name = os.path.splitext(os.path.basename(genai_csv_file))[0]
        report_filename = f'comparison_report_{base_name}_{timestamp}.txt'
        
        # Redirect output to both console and file
        tee = TeeOutput(report_filename)
        sys.stdout = tee
        
        try:
            print("="*60)
            print("GENAI DETECTION RESULTS vs GROUND TRUTH COMPARISON")
            print("="*60)
            print(f"Report generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print()
            
            merged_df, correctly_identified, accuracy = compare_results(genai_csv_file, gt_csv_file)
            
            print("\n" + "="*60)
            print("SUMMARY")
            print("="*60)
            print(f"Number of emails correctly identified as having no issues: {len(correctly_identified)}")
            print(f"Overall accuracy: {accuracy:.2f}%")
        
        finally:
            # Restore stdout and close file
            sys.stdout = tee.terminal
            tee.close()
            print(f"\nReport saved to: {report_filename}")

