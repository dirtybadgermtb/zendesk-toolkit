#!/usr/bin/env python3
"""
Solved Tickets Analysis Script

This script analyzes and visualizes Zendesk solved ticket data, categorizes tickets
into 'Include' and 'Remove' groups for reporting, and evaluates the accuracy of 
the automated classification.
"""

import os
import argparse
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from src.data_processor import (
    load_data, 
    clean_data, 
    categorize_tickets, 
    evaluate_ticket_classification, 
    get_misclassified_tickets
)
from src.visualization import set_plotting_style, plot_distribution, plot_correlation_matrix

def analyze_solved_tickets(
    input_file: str, 
    output_file: Optional[str] = None, 
    visualize: bool = True,
    save_figures: bool = False
) -> Dict:
    """
    Analyze solved tickets data and classify them for reporting.
    
    Args:
        input_file: Path to the CSV file with solved ticket data
        output_file: Optional path to save the processed results
        visualize: Whether to display visualizations
        save_figures: Whether to save figures to files
        
    Returns:
        Dictionary with classification metrics and analysis results
    """
    print(f"Loading data from {input_file}...")
    df = load_data(input_file)
    print(f"Loaded {len(df)} tickets.")
    
    # Clean the data
    print("Cleaning data...")
    df_clean = clean_data(df)
    
    # Categorize tickets (automatic classification)
    print("Categorizing tickets...")
    df_result = categorize_tickets(df_clean)
    
    # Get the actual column name for the ground truth (may vary)
    ground_truth_column = None
    for col in df_result.columns:
        if 'include vs remove' in col.lower():
            ground_truth_column = col
            break
    
    results = {}
    if ground_truth_column:
        # Evaluate the accuracy of our classification
        print("Evaluating classification accuracy...")
        
        # Filter to only rows with ground truth values
        df_with_truth = df_result[df_result[ground_truth_column].notna()].copy()
        
        if len(df_with_truth) > 0:
            metrics = evaluate_ticket_classification(df_with_truth)
            results["metrics"] = metrics
            
            # Print metrics summary
            print(f"\nClassification Metrics:")
            print(f"  Accuracy: {metrics['accuracy']:.2%}")
            print(f"  Total samples with ground truth: {metrics['total_samples']}")
            print(f"  Correct predictions: {metrics['correct_predictions']}")
            print(f"  True includes: {metrics['true_include']}")
            print(f"  False includes: {metrics['false_include']}")
            print(f"  True removes: {metrics['true_remove']}")
            print(f"  False removes: {metrics['false_remove']}")
            
            # Get misclassified tickets
            should_include, should_remove = get_misclassified_tickets(df_with_truth)
            results["should_include_but_removed"] = should_include
            results["should_remove_but_included"] = should_remove
            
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
            print("No tickets with ground truth values found for evaluation.")
    else:
        print("No ground truth column found for evaluation.")
    
    # Save the processed results
    if output_file:
        df_result.to_csv(output_file, index=False)
        print(f"Saved classified tickets to {output_file}")
    
    # Visualizations
    if visualize:
        print("\nGenerating visualizations...")
        set_plotting_style()
        figures = {}
        
        # 1. Distribution of Auto Include vs. Ground Truth
        fig, ax = plt.subplots(figsize=(10, 6))
        counts = df_result['Auto Include'].value_counts()
        sns.barplot(x=counts.index, y=counts.values, ax=ax)
        ax.set_title('Ticket Classification Distribution (Auto Include)')
        ax.set_xlabel('Classification')
        ax.set_ylabel('Count')
        plt.tight_layout()
        figures['classification_distribution'] = fig
        
        if ground_truth_column:
            # 2. Compare ground truth and auto classification
            df_truth = df_result[df_result[ground_truth_column].notna()]
            if len(df_truth) > 0:
                fig, ax = plt.subplots(figsize=(12, 6))
                pd.crosstab(
                    df_truth[ground_truth_column], 
                    df_truth['Auto Include'], 
                    normalize='index'
                ).plot(kind='bar', ax=ax)
                ax.set_title('Auto Include vs. Ground Truth (Normalized)')
                ax.set_xlabel('Ground Truth')
                ax.set_ylabel('Proportion')
                ax.legend(title='Auto Include')
                plt.tight_layout()
                figures['ground_truth_comparison'] = fig
        
        # 3. Distribution of ticket categories
        if 'Category' in df_result.columns:
            top_categories = df_result['Category'].value_counts().head(10)
            fig, ax = plt.subplots(figsize=(12, 6))
            sns.barplot(x=top_categories.values, y=top_categories.index, ax=ax)
            ax.set_title('Top 10 Ticket Categories')
            ax.set_xlabel('Count')
            plt.tight_layout()
            figures['top_categories'] = fig
        
        # 4. Resolution time distribution for included/excluded tickets
        if 'Full resolution time (hrs)' in df_result.columns:
            fig, ax = plt.subplots(figsize=(12, 6))
            sns.histplot(
                data=df_result, 
                x='Full resolution time (hrs)',
                hue='Auto Include',
                bins=30,
                element='step',
                ax=ax
            )
            ax.set_title('Resolution Time Distribution by Classification')
            ax.set_xlim(0, df_result['Full resolution time (hrs)'].quantile(0.95))  # Limit x-axis for better visualization
            plt.tight_layout()
            figures['resolution_time_dist'] = fig
        
        # 5. First reply time distribution
        if 'First reply time (min)' in df_result.columns:
            fig, ax = plt.subplots(figsize=(12, 6))
            sns.histplot(
                data=df_result,
                x='First reply time (min)',
                hue='Auto Include',
                bins=30,
                element='step',
                ax=ax
            )
            ax.set_title('First Reply Time Distribution by Classification')
            ax.set_xlim(0, df_result['First reply time (min)'].quantile(0.95))  # Limit x-axis for better visualization
            plt.tight_layout()
            figures['first_reply_time_dist'] = fig
        
        # 6. Communication channels distribution
        if 'Ticket channel' in df_result.columns:
            fig, ax = plt.subplots(figsize=(10, 6))
            sns.countplot(data=df_result, x='Ticket channel', hue='Auto Include', ax=ax)
            ax.set_title('Ticket Channel Distribution by Classification')
            plt.xticks(rotation=45)
            plt.tight_layout()
            figures['channel_dist'] = fig
        
        # 7. Requester/Submitter Match
        if 'Requester|Submitter Match' in df_result.columns:
            fig, ax = plt.subplots(figsize=(10, 6))
            sns.countplot(data=df_result, x='Requester|Submitter Match', hue='Auto Include', ax=ax)
            ax.set_title('Requester/Submitter Match vs. Classification')
            plt.tight_layout()
            figures['requester_submitter_match'] = fig
        
        # Display or save the figures
        for name, fig in figures.items():
            if save_figures:
                output_dir = Path('figures')
                output_dir.mkdir(exist_ok=True)
                fig.savefig(output_dir / f"{name}.png", dpi=300, bbox_inches='tight')
            plt.show() if visualize else plt.close(fig)
        
        # Add figures to results
        results["figures"] = figures
    
    return results

def main():
    """Main entry point for the script."""
    parser = argparse.ArgumentParser(description='Analyze Zendesk solved ticket data')
    parser.add_argument('input_file', help='Path to the input CSV file with ticket data')
    parser.add_argument('--output', '-o', help='Path to save the processed results')
    parser.add_argument('--no-visualize', action='store_true', help='Skip visualizations')
    parser.add_argument('--save-figures', action='store_true', help='Save visualization figures to files')
    
    args = parser.parse_args()
    
    analyze_solved_tickets(
        args.input_file,
        args.output,
        not args.no_visualize,
        args.save_figures
    )

if __name__ == "__main__":
    main()