#!/usr/bin/env python3
"""
Improved Solved Tickets Analysis Script

This script analyzes Zendesk solved ticket data and categorizes tickets
into 'Include' and 'Remove' groups for reporting with improved rules.
"""

import os
import argparse
import pandas as pd
from typing import Dict, Optional

def load_data(file_path: str) -> pd.DataFrame:
    """Load data from a CSV file."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    
    # Try different encodings to handle potential encoding issues
    encodings = ['utf-8', 'latin1', 'ISO-8859-1', 'cp1252']
    
    for encoding in encodings:
        try:
            return pd.read_csv(file_path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    
    # If all encodings fail, raise an error
    raise ValueError(f"Could not decode the CSV file with any of these encodings: {encodings}")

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

def categorize_tickets_improved(df: pd.DataFrame) -> pd.DataFrame:
    """
    Categorize Zendesk tickets based on improved rules for inclusion/removal in reporting.
    
    This updated version has clearer category-based rules and special handling for internal
    tickets and administrative categories.
    """
    # Create a copy to avoid modifying the input
    df_result = df.copy()
    
    # Initialize the prediction column
    df_result['Auto Include'] = None
    
    # ALWAYS INCLUDE CATEGORIES
    # These categories are always included regardless of other factors
    always_include_categories = [
        'Advanced Vault',
        'iFrame',
        'Gateways', 
        'Export',
        'Import',
        'Spreedly Account',
        'Billing',
        '3DS',
        'APMs',
        'Stored Credentials',
        'Payment Method Distribution',
        'Adding Payment Methods',
        'Network Tokens',
        'GSF/GSRF',
        'Composer General',
        'Dashboard & Reporting',
        'Google Pay',
        'Administrative::2024 Pricing Change'  # Special case: include this admin subcategory
    ]
    
    # Apply always include rule - check if any pattern from the list is in the Category field
    for category in always_include_categories:
        category_match = df_result['Category'].str.contains(category, na=False, case=False)
        df_result.loc[category_match, 'Auto Include'] = 'Include'
    
    # ALWAYS REMOVE CATEGORIES
    # These categories are always removed regardless of other factors (unless they have substantial first reply time)
    always_remove_categories = [
        'Autoresponder/Spam',
        'Notification: Spreedly',
        'Notifications: Gateway/Partner',
        'Administrative',         # Standard administrative tickets (but not 2024 Pricing Change)
        'Administrative::Prospect' # Prospecting tickets
    ]
    
    # Apply always remove rule - unless they have a significant first reply time
    for category in always_remove_categories:
        # Special case for Administrative - don't remove 2024 Pricing Change
        if category == 'Administrative':
            admin_match = (df_result['Category'] == 'Administrative') | \
                         ((df_result['Category'].str.contains('Administrative::', na=False)) & \
                          ~(df_result['Category'].str.contains('2024 Pricing Change', na=False)))
            
            # Only remove if first reply time is blank or short
            has_significant_reply = df_result['First reply time (min)'] > 30
            df_result.loc[admin_match & ~has_significant_reply, 'Auto Include'] = 'Remove'
        else:
            category_match = df_result['Category'].str.contains(f"^{category}", na=False, case=False)
            has_significant_reply = df_result['First reply time (min)'] > 30
            df_result.loc[category_match & ~has_significant_reply, 'Auto Include'] = 'Remove'
    
    # RULE: Include tickets where requester != submitter (customer interaction)
    unhandled = df_result['Auto Include'].isna()
    diff_emails = df_result['Submitter email'] != df_result['Requester email']
    df_result.loc[diff_emails & unhandled, 'Auto Include'] = 'Include'
    
    # RULE: Include all tickets with non-blank first reply time
    has_first_reply = ~df_result['First reply time (min)'].isna()
    df_result.loc[has_first_reply & unhandled, 'Auto Include'] = 'Include'
    
    # RULE: Special handling for internal tickets with "submission from:" pattern
    internal_submission = df_result['Ticket subject'].str.contains('submission from:', na=False, case=False)
    df_result.loc[internal_submission, 'Auto Include'] = 'Include'
    
    # RULE: Remove tickets where both requester and submitter contain spreedly.com AND no reply time
    still_unhandled = df_result['Auto Include'].isna()
    both_spreedly = (
        df_result['Submitter email'].str.contains('spreedly.com', na=False) & 
        df_result['Requester email'].str.contains('spreedly.com', na=False) & 
        df_result['First reply time (min)'].isna()
    )
    df_result.loc[both_spreedly & still_unhandled, 'Auto Include'] = 'Remove'
    
    # RULE: Remove tickets with random character subjects (likely spam)
    spam_subjects = df_result['Ticket subject'].str.contains(r'拿你IP帮我玳打', na=False, regex=True)
    df_result.loc[spam_subjects & still_unhandled, 'Auto Include'] = 'Remove'
    
    # RULE: Include all tickets with company organizations (not Individual User)
    still_unhandled = df_result['Auto Include'].isna()
    is_individual = df_result['Ticket organization name'] == 'Individual User'
    has_org = ~df_result['Ticket organization name'].isna() & ~is_individual
    df_result.loc[has_org & still_unhandled, 'Auto Include'] = 'Include'
    
    # RULE: Default handling for remaining tickets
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
    Analyze solved tickets data and classify them for reporting with improved rules.
    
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
    
    # Categorize tickets with improved rules
    print("Categorizing tickets with improved rules...")
    df_result = categorize_tickets_improved(df_clean)
    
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
    
    # Print top categories by Auto Include value
    include_categories = df_result[df_result['Auto Include'] == 'Include']['Category'].value_counts().head(10)
    remove_categories = df_result[df_result['Auto Include'] == 'Remove']['Category'].value_counts().head(10)
    
    print("\nTop 10 Categories for Auto Include:")
    for category, count in include_categories.items():
        print(f"  {category}: {count}")
    
    print("\nTop 10 Categories for Auto Remove:")
    for category, count in remove_categories.items():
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
    parser = argparse.ArgumentParser(description='Analyze Zendesk solved ticket data with improved rules')
    parser.add_argument('input_file', help='Path to the input CSV file with ticket data')
    parser.add_argument('--output', '-o', help='Path to save the processed results')
    
    args = parser.parse_args()
    
    analyze_solved_tickets(args.input_file, args.output)

if __name__ == "__main__":
    main()