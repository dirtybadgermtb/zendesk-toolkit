#!/usr/bin/env python3
"""
Clean and prepare Zendesk data for classification.

This script modifies the Zendesk API data to match the expected format
for our ticket classification functions.
"""

import pandas as pd
import numpy as np
from typing import Dict, Optional

def ensure_required_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Ensure all required columns exist in the DataFrame.
    
    Args:
        df: Input DataFrame from Zendesk API
        
    Returns:
        DataFrame with all required columns
    """
    # Create a copy to avoid modifying the original
    result_df = df.copy()
    
    # Required columns for our classifier
    required_columns = [
        'Ticket ID',
        'Ticket subject',
        'Category',
        'Ticket organization name',
        'Submitter email',
        'Requester email',
        'Requester|Submitter Match',
        'First reply time (min)',
        'Ticket channel',
        'Ticket created - Date',
        'Ticket solved - Date'
    ]
    
    # Add any missing columns with default values
    for column in required_columns:
        if column not in result_df.columns:
            if column == 'First reply time (min)':
                result_df[column] = 0  # Default to 0 for metrics
            elif column in ['Submitter email', 'Requester email']:
                result_df[column] = ''  # Empty string for emails
            elif column == 'Requester|Submitter Match':
                result_df[column] = True  # Default to True
            elif column in ['Ticket created - Date', 'Ticket solved - Date']:
                result_df[column] = pd.Timestamp.now().strftime('%Y-%m-%d')  # Today's date as default
            else:
                result_df[column] = None  # None for other columns
    
    # Check if First reply time is numeric
    if 'First reply time (min)' in result_df.columns:
        result_df['First reply time (min)'] = pd.to_numeric(
            result_df['First reply time (min)'], errors='coerce'
        ).fillna(0)
    
    return result_df

def classify_zendesk_tickets(df: pd.DataFrame, classifier_func, date_field: str = 'created') -> pd.DataFrame:
    """
    Clean Zendesk data and run the classifier.
    
    Args:
        df: Input DataFrame from Zendesk API
        classifier_func: Function to use for classification
        date_field: Field used for date filtering ('created' or 'solved')
        
    Returns:
        DataFrame with classification results
    """
    print(f"Preparing {date_field} tickets for classification...")
    print(f"Original data has {len(df)} rows and {len(df.columns)} columns")
    
    # Ensure all required columns exist
    prepared_df = ensure_required_columns(df)
    print(f"Prepared data has {len(prepared_df.columns)} columns")
    
    # Apply the classifier
    classified_df = classifier_func(prepared_df)
    print(f"Classification complete: {sum(classified_df['Auto Include'] == 'Include')} included, "
          f"{sum(classified_df['Auto Include'] == 'Remove')} removed")
    
    return classified_df

if __name__ == "__main__":
    # Test with a sample DataFrame
    test_df = pd.DataFrame({
        'Ticket ID': [1, 2, 3],
        'Ticket subject': ['Test 1', 'Test 2', 'Test 3']
    })
    
    # Simple classifier function for testing
    def dummy_classifier(df):
        df = df.copy()
        df['Auto Include'] = 'Include'
        return df
    
    result = classify_zendesk_tickets(test_df, dummy_classifier)
    print(result)