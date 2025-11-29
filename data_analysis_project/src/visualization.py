"""
Visualization module for the data analysis project.

This module contains functions for creating various plots and visualizations.
"""

import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd
import numpy as np
from typing import Optional, List, Tuple, Dict, Union


def set_plotting_style() -> None:
    """Set the default plotting style for consistent visualizations."""
    plt.style.use('seaborn-v0_8-whitegrid')
    sns.set_palette('viridis')
    plt.rcParams['figure.figsize'] = (10, 6)
    plt.rcParams['font.size'] = 12


def plot_distribution(
    df: pd.DataFrame, 
    column: str, 
    title: Optional[str] = None, 
    kde: bool = True
) -> plt.Figure:
    """
    Create a histogram with optional KDE for a numeric column.
    
    Args:
        df: DataFrame containing the data
        column: Column name to plot
        title: Optional plot title
        kde: Whether to include KDE curve
        
    Returns:
        Figure object for the plot
    """
    fig, ax = plt.subplots()
    sns.histplot(df[column], kde=kde, ax=ax)
    
    if title:
        ax.set_title(title)
    else:
        ax.set_title(f'Distribution of {column}')
    
    ax.set_xlabel(column)
    ax.set_ylabel('Frequency')
    
    plt.tight_layout()
    return fig


def plot_correlation_matrix(
    df: pd.DataFrame, 
    columns: Optional[List[str]] = None,
    cmap: str = 'coolwarm'
) -> plt.Figure:
    """
    Create a correlation matrix heatmap.
    
    Args:
        df: DataFrame containing the data
        columns: Optional list of columns to include (default: all numeric columns)
        cmap: Colormap for the heatmap
        
    Returns:
        Figure object for the plot
    """
    if columns:
        corr_df = df[columns].corr()
    else:
        corr_df = df.select_dtypes(include=['number']).corr()
    
    fig, ax = plt.subplots(figsize=(10, 8))
    sns.heatmap(corr_df, annot=True, cmap=cmap, center=0, ax=ax)
    ax.set_title('Correlation Matrix')
    
    plt.tight_layout()
    return fig


def plot_scatter(
    df: pd.DataFrame, 
    x: str, 
    y: str, 
    hue: Optional[str] = None,
    title: Optional[str] = None
) -> plt.Figure:
    """
    Create a scatter plot.
    
    Args:
        df: DataFrame containing the data
        x: Column name for x-axis
        y: Column name for y-axis
        hue: Optional column name for color grouping
        title: Optional plot title
        
    Returns:
        Figure object for the plot
    """
    fig, ax = plt.subplots()
    sns.scatterplot(data=df, x=x, y=y, hue=hue, ax=ax)
    
    if title:
        ax.set_title(title)
    else:
        ax.set_title(f'{y} vs {x}')
    
    plt.tight_layout()
    return fig