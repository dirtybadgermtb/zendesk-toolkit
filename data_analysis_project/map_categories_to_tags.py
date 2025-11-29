#!/usr/bin/env python3
"""
Category to Tag Mapping Script

This script maps Zendesk ticket categories to their corresponding tags
using the mapping provided in the ticket-categories&tags.csv file.
It processes tickets from Feb 21-27, 2025 and adds tag information.
"""

import os
import argparse
import pandas as pd
from typing import Dict, Optional, Tuple
from datetime import datetime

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

def load_category_tag_mapping(mapping_file: str) -> Dict[str, str]:
    """
    Load the category to tag mapping from the mapping file.
    
    Args:
        mapping_file: Path to the CSV file with category-tag mapping
        
    Returns:
        Dictionary mapping categories to tags
    """
    mapping_df = load_data(mapping_file)
    
    # Create a dictionary mapping category values to their corresponding tags
    category_to_tag = {}
    for _, row in mapping_df.iterrows():
        category = row['value'].strip() if isinstance(row['value'], str) else row['value']
        tag = row['tag'].strip() if isinstance(row['tag'], str) else row['tag']
        category_to_tag[category] = tag
    
    return category_to_tag

def filter_tickets_by_date_range(
    tickets_df: pd.DataFrame, 
    start_date: str, 
    end_date: str,
    date_column: str = None
) -> pd.DataFrame:
    """Find the appropriate date column and filter tickets by date range"""
    # Determine which date column to use
    if date_column is None:
        # Look for common date column names
        possible_date_columns = [
            'Ticket created - Date', 
            'Ticket solved - Date',
            'Ticket updated - Date'
        ]
        
        for col in possible_date_columns:
            if col in tickets_df.columns:
                date_column = col
                print(f"Using date column: {date_column}")
                break
        
        if date_column is None:
            raise ValueError(f"No recognized date column found. Available columns: {list(tickets_df.columns)}")
    """
    Filter tickets by date range.
    
    Args:
        tickets_df: DataFrame containing ticket data
        start_date: Start date string (format: MM/DD/YY)
        end_date: End date string (format: MM/DD/YY)
        date_column: Column name for the date field
        
    Returns:
        DataFrame filtered to tickets within the date range
    """
    # Convert date strings to datetime objects for comparison
    try:
        tickets_df[date_column] = pd.to_datetime(tickets_df[date_column])
        start = pd.to_datetime(start_date)
        end = pd.to_datetime(end_date)
        
        # Filter to tickets within the date range
        return tickets_df[(tickets_df[date_column] >= start) & (tickets_df[date_column] <= end)]
    except Exception as e:
        print(f"Error parsing dates: {e}")
        # If there's an error, try a different approach assuming MM/DD/YY format
        tickets_df[date_column] = pd.to_datetime(tickets_df[date_column], errors='coerce')
        start = pd.to_datetime(start_date, errors='coerce')
        end = pd.to_datetime(end_date, errors='coerce')
        
        # Filter to tickets within the date range
        return tickets_df[(tickets_df[date_column] >= start) & (tickets_df[date_column] <= end)]

def map_categories_to_tags(
    tickets_file: str,
    mapping_file: str,
    output_file: Optional[str] = None,
    start_date: str = "2/21/25",
    end_date: str = "2/27/25"
) -> Tuple[pd.DataFrame, Dict]:
    """
    Map ticket categories to their corresponding tags.
    
    Args:
        tickets_file: Path to the CSV file with ticket data
        mapping_file: Path to the CSV file with category-tag mapping
        output_file: Optional path to save the results
        start_date: Start date string (format: MM/DD/YY)
        end_date: End date string (format: MM/DD/YY)
        
    Returns:
        Tuple of (DataFrame with tags added, statistics dictionary)
    """
    print(f"Loading ticket data from {tickets_file}...")
    tickets_df = load_data(tickets_file)
    
    print(f"Loading category-tag mapping from {mapping_file}...")
    category_to_tag = load_category_tag_mapping(mapping_file)
    
    # Filter tickets to the specified date range
    print(f"Filtering tickets from {start_date} to {end_date}...")
    filtered_df = filter_tickets_by_date_range(tickets_df, start_date, end_date)
    print(f"Found {len(filtered_df)} tickets in the date range.")
    
    # Add tag column based on category
    filtered_df['Tag'] = filtered_df['Category'].map(category_to_tag)
    
    # Check for missing tags (categories not in the mapping)
    missing_tags = filtered_df[filtered_df['Tag'].isna()]
    if len(missing_tags) > 0:
        print(f"Warning: {len(missing_tags)} tickets have categories not found in the mapping.")
        
        # Identify tickets with null categories vs categories not in mapping
        null_categories = missing_tags[missing_tags['Category'].isna()]
        unknown_categories = missing_tags[~missing_tags['Category'].isna()]
        
        if len(null_categories) > 0:
            print(f"  - {len(null_categories)} tickets have NULL categories")
            
            # For tickets with null categories, let's assign a default tag based on subject keywords
            # First, create a keywords to tag mapping for common topics
            keyword_to_tag = {
                'rate limit': 'api_rate_limiting',
                '429': 'api_rate_limiting',
                'api': 'api',
                'error': 'error',
                'failed': 'error',
                'checkout': 'checkout',
                'test': 'testing',
                'sca': 'stored_credentials',
                '3ds': '3ds_gateway_specific',
                'bin': 'bin_data'
            }
            
            # Apply keyword-based tagging
            for idx, row in null_categories.iterrows():
                subject = str(row['Ticket subject']).lower() if pd.notna(row['Ticket subject']) else ""
                for keyword, tag in keyword_to_tag.items():
                    if keyword in subject:
                        filtered_df.at[idx, 'Tag'] = tag
                        break
            
            # For remaining null categories without keyword matches, use a default tag
            still_missing = filtered_df[(filtered_df['Category'].isna()) & (filtered_df['Tag'].isna())]
            if len(still_missing) > 0:
                filtered_df.loc[still_missing.index, 'Tag'] = 'uncategorized'
        
        if len(unknown_categories) > 0:
            print(f"  - {len(unknown_categories)} tickets have categories not in the mapping:")
            print("    " + ", ".join(unknown_categories['Category'].unique()))
    
    # Calculate statistics
    stats = {
        'total_tickets': len(filtered_df),
        'tickets_with_tags': len(filtered_df[filtered_df['Tag'].notna()]),
        'tickets_without_tags': len(filtered_df[filtered_df['Tag'].isna()]),
        'unique_categories': len(filtered_df['Category'].unique()),
        'unique_tags': len(filtered_df[filtered_df['Tag'].notna()]['Tag'].unique()),
    }
    
    # Add reporting tag based on include/remove column
    # Check for either solved or created column
    inclusion_column = None
    for col in ['Solved: Include vs Remove', 'Created: Include vs Remove']:
        if col in filtered_df.columns:
            inclusion_column = col
            print(f"Using inclusion column: {inclusion_column}")
            break
    
    if inclusion_column:
        filtered_df['Reporting Tag'] = filtered_df[inclusion_column].map({
            'Include': 'include_in_reporting',
            'Remove': 'exclude_from_reporting'
        })
        
        # Calculate reporting stats
        stats['include_in_reporting'] = sum(filtered_df['Reporting Tag'] == 'include_in_reporting')
        stats['exclude_from_reporting'] = sum(filtered_df['Reporting Tag'] == 'exclude_from_reporting')
    
    # Save the results if an output file is specified
    if output_file:
        filtered_df.to_csv(output_file, index=False)
        print(f"Saved results to {output_file}")
    
    return filtered_df, stats

def display_results(df: pd.DataFrame, stats: Dict):
    """Display summary statistics and sample data."""
    print("\nSummary Statistics:")
    print(f"  Total tickets: {stats['total_tickets']}")
    print(f"  Tickets with tags: {stats['tickets_with_tags']}")
    print(f"  Tickets without tags: {stats['tickets_without_tags']}")
    print(f"  Unique categories: {stats['unique_categories']}")
    print(f"  Unique tags: {stats['unique_tags']}")
    
    if 'include_in_reporting' in stats:
        print(f"  Include in reporting: {stats['include_in_reporting']}")
        print(f"  Exclude from reporting: {stats['exclude_from_reporting']}")
    
    print("\nCategory-Tag Distribution:")
    category_tag_counts = df.groupby(['Category', 'Tag']).size().reset_index(name='Count')
    category_tag_counts = category_tag_counts.sort_values('Count', ascending=False)
    
    for _, row in category_tag_counts.head(10).iterrows():
        print(f"  {row['Category']}: {row['Tag']} ({row['Count']} tickets)")
    
    print("\nSample Tagged Tickets:")
    sample = df.sample(min(5, len(df))) if len(df) > 0 else df
    for _, row in sample.iterrows():
        print(f"  Ticket {row['Ticket ID']}: {row['Category']} -> {row['Tag']} (Include/Remove: {row.get('Created: Include vs Remove', 'N/A')})")

def main():
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(description='Map Zendesk ticket categories to tags')
    parser.add_argument('tickets_file', help='Path to the CSV file with ticket data')
    parser.add_argument('mapping_file', help='Path to the CSV file with category-tag mapping')
    parser.add_argument('--output', '-o', help='Path to save the results')
    parser.add_argument('--start-date', default="2/21/25", help='Start date (MM/DD/YY)')
    parser.add_argument('--end-date', default="2/27/25", help='End date (MM/DD/YY)')
    
    args = parser.parse_args()
    
    df, stats = map_categories_to_tags(
        args.tickets_file, 
        args.mapping_file, 
        args.output,
        args.start_date,
        args.end_date
    )
    
    display_results(df, stats)

if __name__ == "__main__":
    main()