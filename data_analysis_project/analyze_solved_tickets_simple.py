#!/usr/bin/env python3
"""
Simplified Solved Tickets Analysis Script

This script analyzes Zendesk solved ticket data and categorizes tickets
into 'Include' and 'Remove' groups for reporting without visualization dependencies.
"""

import os
import argparse
import pandas as pd
from typing import Dict, Optional

def load_data(file_path: str) -> pd.DataFrame:
    """Load data from a CSV file."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    return pd.read_csv(file_path)

def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """Clean the input DataFrame by handling missing values and preparing data for analysis."""
    # Create a copy to avoid modifying the original
    cleaned_df = df.copy()
    
    # Convert First reply time to numeric, handling NaN values
    if 'First reply time (min)' in cleaned_df.columns:
        cleaned_df['First reply time (min)'] = pd.to_numeric(
            cleaned_df['First reply time (min)'], errors='coerce'
        )
    
    # Convert email columns to lowercase for easier comparisons
    if 'Submitter email' in cleaned_df.columns:
        cleaned_df['Submitter email'] = cleaned_df['Submitter email'].str.lower()
    
    if 'Requester email' in cleaned_df.columns:
        cleaned_df['Requester email'] = cleaned_df['Requester email'].str.lower()
    
    return cleaned_df

def categorize_tickets(df: pd.DataFrame) -> pd.DataFrame:
    """Categorize Zendesk tickets based on rules for inclusion/removal in reporting."""
    # Create a copy to avoid modifying the input
    df_result = df.copy()
    
    # Initialize the prediction column
    df_result['Auto Include'] = None
    
    # Rule 1: Always include tickets with First reply time (not blank)
    has_first_reply = ~df_result['First reply time (min)'].isna()
    df_result.loc[has_first_reply, 'Auto Include'] = 'Include'
    
    # Rule 2: Remove tickets where both requester and submitter contain spreedly.com AND first reply time is blank
    both_spreedly = (
        df_result['Submitter email'].str.contains('spreedly.com', na=False) & 
        df_result['Requester email'].str.contains('spreedly.com', na=False) & 
        df_result['First reply time (min)'].isna()
    )
    df_result.loc[both_spreedly, 'Auto Include'] = 'Remove'
    
    # Rule 3: Remove automated notifications and system alerts
    automated_patterns = [
        'do-not-reply@', 
        'noreply@', 
        'no-reply@', 
        'supportnoreply@', 
        'donotreply@', 
        'bot@', 
        'notifications@'
    ]
    
    for pattern in automated_patterns:
        automated_emails = df_result['Submitter email'].str.contains(pattern, na=False, case=False)
        blank_reply_time = df_result['First reply time (min)'].isna()
        df_result.loc[automated_emails & blank_reply_time, 'Auto Include'] = 'Remove'
    
    # Rule 4: Remove tickets with random character subjects (likely spam)
    spam_subjects = df_result['Ticket subject'].str.contains(r'拿你IP帮我玳打', na=False, regex=True)
    df_result.loc[spam_subjects, 'Auto Include'] = 'Remove'
    
    # Rule 5: Check for specific categories that indicate removal
    removal_categories = [
        'Autoresponder/Spam',
        'Notifications: Gateway/Partner',
        'Notification: Spreedly'
    ]
    
    in_removal_category = df_result['Category'].isin(removal_categories)
    blank_reply_time = df_result['First reply time (min)'].isna()
    df_result.loc[in_removal_category & blank_reply_time, 'Auto Include'] = 'Remove'
    
    # Rule 6: Include tickets where requester != submitter (customer interaction)
    diff_emails = df_result['Submitter email'] != df_result['Requester email']
    unhandled = df_result['Auto Include'].isna()
    df_result.loc[diff_emails & unhandled, 'Auto Include'] = 'Include'
    
    # Rule 7: Include all tickets with company organizations (not Individual User)
    is_individual = df_result['Ticket organization name'] == 'Individual User'
    has_org = ~df_result['Ticket organization name'].isna() & ~is_individual
    df_result.loc[has_org & unhandled, 'Auto Include'] = 'Include'
    
    # Rule 8: Always include tickets in specific important categories
    include_categories = [
        'iFrame',
        'Export',
        'Import',
        'Billing',
        'MFA',
        'Advanced Vault',
        'Gateways',
        'Payment Method Distribution',
        'Adding Payment Methods',
        'APMs',
        '3DS'
    ]
    
    # Check if any of the include_categories is contained within the Category field
    for category in include_categories:
        category_match = df_result['Category'].str.contains(category, na=False, case=False)
        df_result.loc[category_match & unhandled, 'Auto Include'] = 'Include'
    
    # Rule 9: Default categorization for remaining tickets
    still_unhandled = df_result['Auto Include'].isna()
    
    # Check for customer communication indicators
    customer_comm_indicator = (
        (df_result['Ticket channel'].isin(['Web', 'Email', 'Messaging', 'Api'])) & 
        (~df_result['Ticket subject'].str.contains('Maintenance|Alert|ABU Registration|Account Updater', 
                                               regex=True, na=False))
    )
    
    df_result.loc[still_unhandled & customer_comm_indicator, 'Auto Include'] = 'Include'
    df_result.loc[still_unhandled, 'Auto Include'] = 'Remove'  # Default remaining to Remove
    
    return df_result

def evaluate_classification(df: pd.DataFrame) -> Dict:
    """Evaluate the classification accuracy."""
    # Find ground truth column
    ground_truth_column = None
    for col in df.columns:
        if 'include vs remove' in col.lower():
            ground_truth_column = col
            break
    
    if not ground_truth_column:
        return {"error": "No ground truth column found"}
    
    # Filter to only rows with ground truth values
    df_with_truth = df[df[ground_truth_column].notna()].copy()
    
    if len(df_with_truth) == 0:
        return {"error": "No tickets with ground truth values found"}
    
    # Calculate metrics
    total = len(df_with_truth)
    correct = sum(df_with_truth[ground_truth_column] == df_with_truth['Auto Include'])
    accuracy = correct / total if total > 0 else 0
    
    # Confusion matrix data
    true_include = sum((df_with_truth[ground_truth_column] == 'Include') & 
                       (df_with_truth['Auto Include'] == 'Include'))
    false_include = sum((df_with_truth[ground_truth_column] == 'Remove') & 
                        (df_with_truth['Auto Include'] == 'Include'))
    true_remove = sum((df_with_truth[ground_truth_column] == 'Remove') & 
                      (df_with_truth['Auto Include'] == 'Remove'))
    false_remove = sum((df_with_truth[ground_truth_column] == 'Include') & 
                       (df_with_truth['Auto Include'] == 'Remove'))
    
    return {
        "ground_truth_column": ground_truth_column,
        "accuracy": accuracy,
        "total_samples": total,
        "correct_predictions": correct,
        "true_include": true_include,
        "false_include": false_include,
        "true_remove": true_remove,
        "false_remove": false_remove
    }

def get_misclassified_tickets(df: pd.DataFrame, ground_truth_column: str) -> tuple:
    """Get tickets that were misclassified."""
    should_include_but_removed = df[
        (df[ground_truth_column] == 'Include') & 
        (df['Auto Include'] == 'Remove')
    ]
    
    should_remove_but_included = df[
        (df[ground_truth_column] == 'Remove') & 
        (df['Auto Include'] == 'Include')
    ]
    
    return should_include_but_removed, should_remove_but_included

def analyze_solved_tickets(
    input_file: str, 
    output_file: Optional[str] = None
) -> Dict:
    """
    Analyze solved tickets data and classify them for reporting.
    
    Args:
        input_file: Path to the CSV file with solved ticket data
        output_file: Optional path to save the processed results
        
    Returns:
        Dictionary with classification metrics and analysis results
    """
    print(f"Loading data from {input_file}...")
    df = load_data(input_file)
    print(f"Loaded {len(df)} tickets.")
    
    # Clean the data
    print("Cleaning data...")
    df_clean = clean_data(df)
    
    # Categorize tickets
    print("Categorizing tickets...")
    df_result = categorize_tickets(df_clean)
    
    # Evaluate classification
    print("Evaluating classification...")
    eval_results = evaluate_classification(df_result)
    
    # Print summary statistics
    print("\nClassification Summary:")
    print(f"  Total tickets: {len(df_result)}")
    include_count = sum(df_result['Auto Include'] == 'Include')
    remove_count = sum(df_result['Auto Include'] == 'Remove')
    print(f"  Auto Include: {include_count} ({include_count/len(df_result)*100:.1f}%)")
    print(f"  Auto Remove: {remove_count} ({remove_count/len(df_result)*100:.1f}%)")
    
    # Print accuracy metrics if available
    if "error" not in eval_results:
        print("\nClassification Accuracy:")
        print(f"  Accuracy: {eval_results['accuracy']:.2%}")
        print(f"  Total evaluated: {eval_results['total_samples']}")
        print(f"  Correct predictions: {eval_results['correct_predictions']}")
        print(f"  True includes: {eval_results['true_include']}")
        print(f"  False includes: {eval_results['false_include']}")
        print(f"  True removes: {eval_results['true_remove']}")
        print(f"  False removes: {eval_results['false_remove']}")
        
        # Get misclassified tickets
        ground_truth_column = eval_results["ground_truth_column"]
        df_with_truth = df_result[df_result[ground_truth_column].notna()].copy()
        should_include, should_remove = get_misclassified_tickets(df_with_truth, ground_truth_column)
        
        # Print misclassification summary
        print(f"\nMisclassified Tickets:")
        print(f"  Should include but were removed: {len(should_include)}")
        print(f"  Should remove but were included: {len(should_remove)}")
        
        if len(should_include) > 0:
            print("\nSample tickets that should be included but were removed:")
            for i, (_, row) in enumerate(should_include.head().iterrows()):
                print(f"  {i+1}. {row.get('Category', 'N/A')} - {row.get('Ticket subject', 'No subject')}")
        
        if len(should_remove) > 0:
            print("\nSample tickets that should be removed but were included:")
            for i, (_, row) in enumerate(should_remove.head().iterrows()):
                print(f"  {i+1}. {row.get('Category', 'N/A')} - {row.get('Ticket subject', 'No subject')}")
    else:
        print(f"\nUnable to evaluate accuracy: {eval_results['error']}")
    
    # Print top categories
    top_categories = df_result['Category'].value_counts().head(10)
    print("\nTop 10 Ticket Categories:")
    for category, count in top_categories.items():
        print(f"  {category}: {count}")
    
    # Save the processed results
    if output_file:
        df_result.to_csv(output_file, index=False)
        print(f"\nSaved classified tickets to {output_file}")
    
    return {
        "total": len(df_result),
        "auto_include": include_count,
        "auto_remove": remove_count,
        "evaluation": eval_results if "error" not in eval_results else None,
        "df_result": df_result
    }

def main():
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(description='Analyze Zendesk solved ticket data')
    parser.add_argument('input_file', help='Path to the input CSV file with ticket data')
    parser.add_argument('--output', '-o', help='Path to save the processed results')
    
    args = parser.parse_args()
    
    analyze_solved_tickets(args.input_file, args.output)

if __name__ == "__main__":
    main()