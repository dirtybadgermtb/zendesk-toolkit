#!/usr/bin/env python3
"""
Quick script to check the accuracy of the created tickets classifier.
"""

import pandas as pd
import sys

def load_data(file_path):
    """Load data with multiple encoding attempts."""
    encodings = ['utf-8', 'latin1', 'ISO-8859-1', 'cp1252']
    
    for encoding in encodings:
        try:
            return pd.read_csv(file_path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    
    raise ValueError(f"Could not decode the file with any of these encodings: {encodings}")

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 get_created_tickets_accuracy.py <created_tickets_file>")
        sys.exit(1)
    
    file_path = sys.argv[1]
    print(f"Loading data from {file_path}...")
    
    try:
        df = load_data(file_path)
        
        # Check if the file has the needed columns
        if 'Created: Include vs Remove' not in df.columns:
            print("Error: File does not have 'Created: Include vs Remove' column")
            sys.exit(1)
        
        # Check if the file has the Auto Include column
        if 'Auto Include' not in df.columns:
            print("Error: File does not have 'Auto Include' column.")
            print("This file probably hasn't been processed by the classifier yet.")
            sys.exit(1)
        
        # Get only rows with both ground truth and prediction
        df_valid = df[df['Created: Include vs Remove'].notna() & df['Auto Include'].notna()]
        
        # Calculate accuracy
        total = len(df_valid)
        correct = sum(df_valid['Created: Include vs Remove'] == df_valid['Auto Include'])
        accuracy = correct / total if total > 0 else 0
        
        # Calculate confusion matrix
        true_include = sum((df_valid['Created: Include vs Remove'] == 'Include') & 
                           (df_valid['Auto Include'] == 'Include'))
        false_include = sum((df_valid['Created: Include vs Remove'] == 'Remove') & 
                            (df_valid['Auto Include'] == 'Include'))
        true_remove = sum((df_valid['Created: Include vs Remove'] == 'Remove') & 
                          (df_valid['Auto Include'] == 'Remove'))
        false_remove = sum((df_valid['Created: Include vs Remove'] == 'Include') & 
                           (df_valid['Auto Include'] == 'Remove'))
        
        # Print results
        print("\nClassification Accuracy Results:")
        print(f"Total tickets: {total}")
        print(f"Correct predictions: {correct}")
        print(f"Accuracy: {accuracy:.2%}\n")
        
        print("Confusion Matrix:")
        print(f"True Include (correctly included): {true_include}")
        print(f"False Include (should be removed but included): {false_include}")
        print(f"True Remove (correctly removed): {true_remove}")
        print(f"False Remove (should be included but removed): {false_remove}\n")
        
        # Get distribution of categories
        print("Distribution by Category:")
        category_counts = df_valid.groupby(['Category', 'Auto Include']).size().unstack(fill_value=0)
        if 'Include' in category_counts.columns and 'Remove' in category_counts.columns:
            for category, row in category_counts.iterrows():
                include = row.get('Include', 0)
                remove = row.get('Remove', 0)
                total_cat = include + remove
                print(f"{category}: {include} include, {remove} remove (total: {total_cat})")
        
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()