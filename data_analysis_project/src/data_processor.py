"""
Data processing module for the data analysis project.

This module contains functions for loading, cleaning, and transforming data,
as well as specialized functions for processing Zendesk ticket data.
"""

import os
import pandas as pd
import numpy as np
import re
from typing import Dict, List, Optional, Union, Tuple


def load_data(file_path: str) -> pd.DataFrame:
    """
    Load data from a CSV file.
    
    Args:
        file_path: Path to the CSV file
        
    Returns:
        DataFrame containing the loaded data
        
    Raises:
        FileNotFoundError: If the file does not exist
    """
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
    """
    Clean the input DataFrame by handling missing values and preparing data for analysis.
    
    Args:
        df: Input DataFrame
        
    Returns:
        Cleaned DataFrame
    """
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


def feature_engineering(df: pd.DataFrame) -> pd.DataFrame:
    """
    Create new features from existing ones.
    
    Args:
        df: Input DataFrame
        
    Returns:
        DataFrame with new features
    """
    # Create a copy to avoid modifying the original
    result_df = df.copy()
    
    # Add more feature engineering steps as needed
    
    return result_df


def split_data(
    df: pd.DataFrame, 
    target_col: str, 
    test_size: float = 0.2, 
    random_state: int = 42
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """
    Split data into training and testing sets.
    
    Args:
        df: Input DataFrame
        target_col: Name of the target column
        test_size: Proportion of the data to include in the test split
        random_state: Random seed for reproducibility
        
    Returns:
        X_train, X_test, y_train, y_test
    """
    from sklearn.model_selection import train_test_split
    
    X = df.drop(columns=[target_col])
    y = df[target_col]
    
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state
    )
    
    return X_train, X_test, y_train, y_test


# Ticket processing functions

def categorize_tickets(df: pd.DataFrame) -> pd.DataFrame:
    """
    Categorize Zendesk tickets based on rules for inclusion/removal in reporting.
    
    Args:
        df: Cleaned DataFrame with ticket data
        
    Returns:
        DataFrame with a new column 'Auto Include' showing the prediction
    """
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
        r'^\[spreedly account updater\]',
        r'do-not-reply@',
        r'noreply@',
        r'no-reply@',
        r'supportnoreply@',
        r'donotreply@',
        r'bot@',
        r'notifications?@'
    ]
    
    pattern = '|'.join(automated_patterns)
    automated_emails = df_result['Submitter email'].str.lower().str.contains(pattern, regex=True, na=False)
    blank_reply_time = df_result['First reply time (min)'].isna()
    
    df_result.loc[automated_emails & blank_reply_time, 'Auto Include'] = 'Remove'
    
    # Rule 4: Remove tickets with random character subjects (likely spam)
    random_char_pattern = r'[a-zA-Z]{1,3}[a-zA-Z0-9_]{2,4}__IP_.+__[0-9OA-Za-z]+\+qun\d+'
    spam_subjects = df_result['Ticket subject'].str.contains(random_char_pattern, regex=True, na=False)
    df_result.loc[spam_subjects, 'Auto Include'] = 'Remove'
    
    # Rule 5: Check for specific categories that indicate removal
    removal_categories = [
        'Autoresponder/Spam',
        'Notifications: Gateway/Partner'
    ]
    
    in_removal_category = df_result['Category'].isin(removal_categories)
    df_result.loc[in_removal_category & blank_reply_time, 'Auto Include'] = 'Remove'
    
    # Rule 6: Include tickets where requester != submitter (customer interaction)
    diff_emails = df_result['Submitter email'] != df_result['Requester email']
    unhandled = df_result['Auto Include'].isna()
    
    df_result.loc[diff_emails & unhandled, 'Auto Include'] = 'Include'
    
    # Rule 7: Include all tickets with company organizations (not Individual User)
    is_individual = df_result['Ticket organization name'] == 'Individual User'
    has_org = ~df_result['Ticket organization name'].isna() & ~is_individual
    
    df_result.loc[has_org & unhandled, 'Auto Include'] = 'Include'
    
    # Rule 8: Handle notifications from Spreedly
    is_notification = df_result['Category'] == 'Notification: Spreedly'
    is_notification_blank = is_notification & blank_reply_time
    
    df_result.loc[is_notification_blank, 'Auto Include'] = 'Remove'
    
    # Rule 9: Always include tickets in specific categories with customer interaction
    include_categories = [
        'iFrame',
        'Export',
        'Import',
        'Billing',
        'MFA',
        'Advanced Vault',
        'Gateways',
        'Customer Ticket Traction',
        'Payment Method Distribution',
        'Adding Payment Methods',
        'APMs',
        'Document Request',
        '3DS'
    ]
    
    # Check if any of the include_categories is contained within the Category field
    def matches_include_category(category: str) -> bool:
        if pd.isna(category):
            return False
        return any(inc_cat in category for inc_cat in include_categories)
    
    df_result['Matches Include Category'] = df_result['Category'].apply(matches_include_category)
    
    df_result.loc[df_result['Matches Include Category'] & unhandled, 'Auto Include'] = 'Include'
    
    # Rule 10: Default categorization for remaining tickets
    still_unhandled = df_result['Auto Include'].isna()
    
    # Check for customer communication indicators
    customer_comm_indicator = (
        (df_result['Ticket channel'].isin(['Web', 'Email', 'Messaging'])) & 
        (~df_result['Ticket subject'].str.contains('Maintenance|Alert|ABU Registration|Account Updater', 
                                                  regex=True, na=False))
    )
    
    df_result.loc[still_unhandled & customer_comm_indicator, 'Auto Include'] = 'Include'
    df_result.loc[still_unhandled, 'Auto Include'] = 'Remove'  # Default remaining to Remove
    
    # Remove the temporary column
    df_result = df_result.drop('Matches Include Category', axis=1)
    
    return df_result


def evaluate_ticket_classification(df: pd.DataFrame) -> Dict:
    """
    Evaluate the accuracy of the ticket auto-categorization.
    
    Args:
        df: DataFrame with 'Created: Include vs Remove' and 'Auto Include' columns
        
    Returns:
        Dictionary with accuracy metrics
    """
    total = len(df)
    correct = sum(df['Created: Include vs Remove'] == df['Auto Include'])
    accuracy = correct / total if total > 0 else 0
    
    # Confusion matrix data
    true_include = sum((df['Created: Include vs Remove'] == 'Include') & 
                       (df['Auto Include'] == 'Include'))
    false_include = sum((df['Created: Include vs Remove'] == 'Remove') & 
                        (df['Auto Include'] == 'Include'))
    true_remove = sum((df['Created: Include vs Remove'] == 'Remove') & 
                      (df['Auto Include'] == 'Remove'))
    false_remove = sum((df['Created: Include vs Remove'] == 'Include') & 
                       (df['Auto Include'] == 'Remove'))
    
    return {
        'accuracy': accuracy,
        'total_samples': total,
        'correct_predictions': correct,
        'true_include': true_include,
        'false_include': false_include,
        'true_remove': true_remove,
        'false_remove': false_remove
    }


def get_misclassified_tickets(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Get tickets that were misclassified by the auto-categorization.
    
    Args:
        df: DataFrame with 'Created: Include vs Remove' and 'Auto Include' columns
        
    Returns:
        Tuple of (should_include_but_removed, should_remove_but_included) DataFrames
    """
    should_include_but_removed = df[
        (df['Created: Include vs Remove'] == 'Include') & 
        (df['Auto Include'] == 'Remove')
    ]
    
    should_remove_but_included = df[
        (df['Created: Include vs Remove'] == 'Remove') & 
        (df['Auto Include'] == 'Include')
    ]
    
    return should_include_but_removed, should_remove_but_included


def process_zendesk_tickets(input_file: str, output_file: str) -> Dict:
    """
    Process Zendesk tickets and determine inclusion/removal status.
    
    Args:
        input_file: Path to the input CSV file with ticket data
        output_file: Path to save the processed results
        
    Returns:
        Dictionary with classification accuracy metrics
    """
    # Load and clean data
    df = load_data(input_file)
    df_clean = clean_data(df)
    
    # Categorize tickets
    df_result = categorize_tickets(df_clean)
    
    # Evaluate accuracy
    metrics = evaluate_ticket_classification(df_result)
    
    # Save results
    df_result.to_csv(output_file, index=False)
    
    return metrics