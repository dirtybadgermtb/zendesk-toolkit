#!/usr/bin/env python3
"""
Script to generate visualizations of the ticket classification results.
"""

import os
import csv
import pandas as pd
import matplotlib.pyplot as plt
from src.visualization import set_plotting_style
import seaborn as sns

def load_data(file_path):
    """Load data from the classified tickets CSV."""
    return pd.read_csv(file_path)

def create_visualizations(df, output_dir):
    """Create visualizations for the ticket classification results."""
    # Set the plotting style
    set_plotting_style()
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    # 1. Confusion Matrix
    plt.figure(figsize=(8, 6))
    confusion_data = pd.crosstab(
        df['Created: Include vs Remove'], 
        df['Auto Include'],
        rownames=['Actual'], 
        colnames=['Predicted']
    )
    sns.heatmap(confusion_data, annot=True, fmt='d', cmap='Blues')
    plt.title('Confusion Matrix')
    plt.tight_layout()
    plt.savefig(f'{output_dir}/confusion_matrix.png')
    
    # 2. Classification by Category
    plt.figure(figsize=(12, 8))
    category_counts = df.groupby(['Category', 'Auto Include']).size().unstack(fill_value=0)
    category_counts.plot(kind='barh', stacked=True)
    plt.title('Ticket Classification by Category')
    plt.xlabel('Number of Tickets')
    plt.ylabel('Category')
    plt.tight_layout()
    plt.savefig(f'{output_dir}/classification_by_category.png')
    
    # 3. First Reply Time Distribution
    plt.figure(figsize=(10, 6))
    # Convert to numeric if not already
    df['First reply time (min)'] = pd.to_numeric(df['First reply time (min)'], errors='coerce')
    sns.histplot(
        data=df[df['First reply time (min)'].notna()], 
        x='First reply time (min)', 
        hue='Auto Include',
        bins=20,
        multiple='stack'
    )
    plt.title('Distribution of First Reply Time')
    plt.xlabel('First Reply Time (minutes)')
    plt.tight_layout()
    plt.savefig(f'{output_dir}/first_reply_time_distribution.png')
    
    # 4. Channel Distribution
    plt.figure(figsize=(10, 6))
    channel_counts = df.groupby(['Ticket channel', 'Auto Include']).size().unstack(fill_value=0)
    channel_counts.plot(kind='bar', stacked=True)
    plt.title('Ticket Classification by Channel')
    plt.xlabel('Channel')
    plt.ylabel('Number of Tickets')
    plt.tight_layout()
    plt.savefig(f'{output_dir}/classification_by_channel.png')
    
    # 5. Email Domain Analysis for Included vs Removed
    plt.figure(figsize=(12, 8))
    
    # Extract email domains
    df['Submitter Domain'] = df['Submitter email'].str.split('@').str[1]
    top_domains = df['Submitter Domain'].value_counts().head(10).index
    
    # Filter to top domains
    domain_data = df[df['Submitter Domain'].isin(top_domains)]
    domain_counts = domain_data.groupby(['Submitter Domain', 'Auto Include']).size().unstack(fill_value=0)
    
    domain_counts.plot(kind='barh', stacked=True)
    plt.title('Ticket Classification by Top Email Domains')
    plt.xlabel('Number of Tickets')
    plt.ylabel('Email Domain')
    plt.tight_layout()
    plt.savefig(f'{output_dir}/classification_by_domain.png')
    
    print(f"Visualizations saved to {output_dir}/")

def main():
    input_file = "final_classified_tickets.csv"
    output_dir = "ticket_visualizations"
    
    print(f"Loading data from {input_file}...")
    try:
        df = load_data(input_file)
        print(f"Creating visualizations...")
        create_visualizations(df, output_dir)
    except Exception as e:
        print(f"Error: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    main()