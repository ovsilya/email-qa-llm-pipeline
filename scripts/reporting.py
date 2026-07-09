"""
Reporting and Output Utilities for Email QA System

This module handles all output generation including:
- Console summary printing
- CSV file saving
- Markdown summary generation
"""

from pathlib import Path
from typing import Union

import pandas as pd
from baseline_detection import ISSUE_WEIGHTS as BASELINE_ISSUE_WEIGHTS


def print_console_summary(
    df: pd.DataFrame,
    successful_detections: int,
    failed_detections: int,
    rate_limit_count: int,
) -> None:
    """Prints a summary of detection results to the console.
    
    Args:
        df: DataFrame with detection results
        successful_detections: Number of successful detections
        failed_detections: Number of failed detections
        rate_limit_count: Number of rate limit issues encountered
    """
    print("\n" + "=" * 80)
    print("GENAI DETECTION SUMMARY")
    print("=" * 80)
    print(f"Total emails processed: {len(df)}")
    print(f"Successful detections: {successful_detections}")
    print(f"Failed detections: {failed_detections}")
    if rate_limit_count > 0:
        print(
            f"Rate limit issues encountered: {rate_limit_count} (consider reducing --workers)"
        )
    
    # Vision fallback statistics
    if "vision_fallback_used" in df.columns:
        vision_fallback_count = df["vision_fallback_used"].sum()
        if vision_fallback_count > 0:
            print(f"Vision fallback used: {vision_fallback_count} emails ({vision_fallback_count/len(df)*100:.1f}%)")

    if successful_detections > 0:
        # Issue statistics
        total_emails = len(df)
        emails_with_issues = (df["num_issues"] > 0).sum()
        avg_issues = df["num_issues"].mean()
        avg_severity = df["weighted_severity"].mean()

        print(
            f"Emails with issues: {emails_with_issues} ({emails_with_issues/total_emails*100:.1f}%)"
        )
        print(f"Average issues per email: {avg_issues:.1f}")
        print(f"Average weighted severity: {avg_severity:.1f}")

        # Top issues
        print("\n" + "-" * 40)
        print("ISSUE BREAKDOWN")
        print("-" * 40)
        for issue_key, weight in BASELINE_ISSUE_WEIGHTS.items():
            if issue_key in df.columns:
                count = df[issue_key].sum()
                percentage = count / total_emails * 100
                # Simplified labels - just show weight instead of severity labels
                print(f"  {issue_key}: {count} emails ({percentage:.1f}%) [Weight: {weight}]")

        # Block Completeness Statistics
        print("\n" + "-" * 40)
        print("BLOCK COMPLETENESS")
        print("-" * 40)
        block_names = {
            "no_subject": "Subject",
            "no_header": "Header",
            "no_hero": "Hero",
            "no_body": "Body",
            "no_view_online": "View Online",
            "no_footer": "Footer",
        }
        for col, block_name in block_names.items():
            if col in df.columns:
                count = df[col].sum()
                percentage = count / total_emails * 100
                print(f"  Missing {block_name}: {count} emails ({percentage:.1f}%)")


def save_results(
    df: pd.DataFrame, 
    output_file: Union[str, Path],
) -> None:
    """Save detection results to CSV.
    
    Args:
        df: DataFrame with detection results
        output_file: Path to output CSV file
    """
    # Create results directory if it doesn't exist
    Path(output_file).parent.mkdir(parents=True, exist_ok=True)

    # Select columns for output (matching baseline format)
    output_columns = [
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

    # Filter to only include columns that exist
    available_columns = [col for col in output_columns if col in df.columns]

    if available_columns:
        # Convert Path to string if needed
        output_path = str(output_file)
        df[available_columns].to_csv(output_path, index=False)
        print(f"\nResults saved to: {output_path}")
        print(f"Columns: {len(available_columns)}")
    else:
        print("WARN: No valid columns found for output")


def generate_genai_summary(df: pd.DataFrame, summary_file: Union[str, Path]) -> None:
    """Generates comprehensive summary markdown file similar to baseline summary.
    
    Args:
        df: DataFrame with detection results
        summary_file: Path to output markdown summary file
    """
    if df.empty:
        print("WARN: Cannot generate summary - no data available")
        return

    summary_lines = []
    summary_lines.append("# GenAI Detection Summary\n\n")

    total_emails = len(df)
    emails_with_issues = (df["num_issues"] > 0).sum()
    emails_without_issues = (df["num_issues"] == 0).sum()
    avg_issues = df["num_issues"].mean()
    max_issues = df["num_issues"].max()
    avg_weighted_severity = df["weighted_severity"].mean()
    max_weighted_severity = df["weighted_severity"].max()

    summary_lines.append(f"- **Total emails analyzed:** {total_emails}\n")
    summary_lines.append(
        f"- **Emails with issues:** {emails_with_issues} ({emails_with_issues / total_emails * 100:.1f}%)\n"
    )
    summary_lines.append(
        f"- **Emails without issues:** {emails_without_issues} ({emails_without_issues / total_emails * 100:.1f}%)\n"
    )
    summary_lines.append(f"- **Average issues per email:** {avg_issues:.1f}\n")
    summary_lines.append(f"- **Max issues in single email:** {max_issues}\n")
    summary_lines.append(
        f"- **Average weighted severity:** {avg_weighted_severity:.1f}\n"
    )
    summary_lines.append(f"- **Max weighted severity:** {max_weighted_severity}\n")
    
    # Vision fallback statistics
    if "vision_fallback_used" in df.columns:
        vision_fallback_count = df["vision_fallback_used"].sum()
        summary_lines.append(f"- **Vision fallback used:** {vision_fallback_count} emails ({vision_fallback_count/total_emails*100:.1f}%)\n")

    if avg_weighted_severity <= 3:
        quality_status = "EXCELLENT"
    elif avg_weighted_severity <= 6:
        quality_status = "GOOD"
    elif avg_weighted_severity <= 9:
        quality_status = "NEEDS IMPROVEMENT"
    else:
        quality_status = "NEEDS URGENT ATTENTION"

    summary_lines.append(f"\n## Overall Email Quality: {quality_status}\n\n")
    summary_lines.append(f"- **{emails_without_issues}** emails are issue-free\n")
    summary_lines.append(f"- **{emails_with_issues}** emails need attention\n")

    summary_lines.append("\n## Issue Detection Breakdown by Category\n\n")

    summary_lines.append("### Content Quality Issues\n\n")
    content_issues = {
        "no_subject": "Missing subject line",
        "no_first_name": "Missing personalization (first name)",
        "no_offer": "Missing offer details",
    }
    for col, description in content_issues.items():
        if col in df.columns:
            count = df[col].sum()
            percentage = count / total_emails * 100
            weight = BASELINE_ISSUE_WEIGHTS.get(col, 1)
            summary_lines.append(
                f"- **{description}:** {count} emails ({percentage:.1f}%) [Weight: {weight}]\n"
            )

    summary_lines.append("\n### Technical Issues\n\n")
    technical_issues = {
        "has_broken_links": "Broken or empty links",
        "no_phone_number": "Missing phone number",
        "no_unsub_link": "Missing unsubscribe link",
    }
    for col, description in technical_issues.items():
        if col in df.columns:
            count = df[col].sum()
            percentage = count / total_emails * 100
            weight = BASELINE_ISSUE_WEIGHTS.get(col, 1)
            summary_lines.append(
                f"- **{description}:** {count} emails ({percentage:.1f}%) [Weight: {weight}]\n"
            )

    summary_lines.append("\n### Marketing & Analytics Issues\n\n")
    marketing_issues = {
        "no_utm": "Missing UTM parameters",
        "no_required_utm": "Missing required UTM parameters",
    }
    for col, description in marketing_issues.items():
        if col in df.columns:
            count = df[col].sum()
            percentage = count / total_emails * 100
            weight = BASELINE_ISSUE_WEIGHTS.get(col, 1)
            summary_lines.append(
                f"- **{description}:** {count} emails ({percentage:.1f}%) [Weight: {weight}]\n"
            )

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
        if col in df.columns:
            count = df[col].sum()
            percentage = count / total_emails * 100
            summary_lines.append(
                f"- **Missing {block_name}:** {count} emails ({percentage:.1f}%)\n"
            )

    summary_lines.append("\n## Most Problematic Emails (High Severity)\n\n")
    high_severity_emails = df[df["weighted_severity"] >= 6].sort_values(
        "weighted_severity", ascending=False
    )
    if len(high_severity_emails) > 0:
        for i, (_, row) in enumerate(high_severity_emails.head(5).iterrows(), 1):
            summary_lines.append(f"### {i}. {row['file_name']}\n\n")

            specific_issues = []
            for col in df.columns:
                if col.startswith("no_") or col in ["has_broken_links"]:
                    if col in row and row[col]:
                        weight = BASELINE_ISSUE_WEIGHTS.get(col, 1)
                        issue_name = col.replace("no_", "").replace("_", " ").title()
                        specific_issues.append(f"{issue_name} (W:{weight})")

            if specific_issues:
                summary_lines.append(f"- **Issues:** {', '.join(specific_issues)}\n")
                summary_lines.append(f"- **Number of issues:** {row['num_issues']}\n")
                summary_lines.append(
                    f"- **Severity score:** {row['weighted_severity']}\n\n"
                )
    else:
        summary_lines.append(
            "No emails with high severity found - excellent quality!\n\n"
        )

    summary_lines.append("\n## Issue Severity Distribution\n\n")
    severity_counts = df["weighted_severity"].value_counts().sort_index()
    for severity, count in severity_counts.items():
        percentage = count / total_emails * 100
        summary_lines.append(
            f"- **Severity {severity}:** {count} emails ({percentage:.1f}%)\n"
        )

    Path(summary_file).parent.mkdir(parents=True, exist_ok=True)
    with open(summary_file, "w", encoding="utf-8") as f:
        f.write("".join(summary_lines))
    print(f"\nGenAI detection summary saved to {summary_file}")

