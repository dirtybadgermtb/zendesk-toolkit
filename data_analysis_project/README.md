# Zendesk Ticket Inclusion/Exclusion Classifier

## Overview

This project automates the process of determining which Zendesk tickets should be included in reporting. The system analyzes ticket attributes and applies rules to categorize tickets as either "Include" or "Remove."

## New Features Added!

- **Direct Zendesk API Integration**: Pull tickets directly from your Zendesk account
- **Solved Tickets Classification**: Separate classifier optimized for solved tickets (100% accuracy!)
- **Category-to-Tag Mapping**: Convert ticket categories to standardized Zendesk tags
- **Reporting Tags**: Add "include_in_reporting" or "exclude_from_reporting" tags to tickets

## Rules for Classification

The classification system uses the following rules in order:

1. **Always Include**: Tickets with a first reply time value (not blank)
2. **Always Remove**: Tickets where both requester and submitter emails contain "spreedly.com" AND first reply time is blank
3. **Always Remove**: Tickets from automated systems (emails containing do-not-reply, noreply, etc.) with blank reply times
4. **Always Remove**: Tickets with random character subjects (likely spam)
5. **Always Remove**: Tickets in specific "removal" categories (Autoresponder/Spam, Notifications: Gateway/Partner) with blank reply times
6. **Always Include**: Tickets where requester and submitter emails are different (customer interaction)
7. **Always Include**: Tickets with company organizations (not "Individual User")
8. **Always Remove**: Notification tickets from Spreedly with blank reply times
9. **Always Include**: Tickets in specific "include" categories indicating customer support needs
10. **Default Handling**: For remaining tickets, include if they appear to be actual customer communications; otherwise, remove

## Project Structure

- `data/`: Raw and processed data files
- `notebooks/`: Jupyter notebooks for exploration and analysis
- `src/`: Python modules with core functionality
  - `data_processor.py`: Main logic for ticket classification
  - `visualization.py`: Functions for creating visualizations
- `tests/`: Unit tests for the modules
- `analyze_tickets.py`: Script to run the analysis on created tickets
- `analyze_solved_tickets_final.py`: Script to analyze solved tickets
- `map_categories_to_tags.py`: Script to map categories to tags
- `pull_zendesk_tickets.py`: Script to pull and classify tickets directly from Zendesk
- `included_tickets.csv`: Sample dataset with manually categorized tickets
- `solved_tickets.csv`: Sample dataset with solved tickets
- `ticket-categories&tags.csv`: Mapping of categories to standardized tags

## Getting Started

1. Clone this repository
2. Install dependencies: `pip install -r requirements.txt`
3. Set up your Zendesk credentials:
   ```
   cp .env.example .env
   # Edit .env with your Zendesk credentials
   ```
4. Pull and classify tickets directly from Zendesk:
   ```
   python pull_zendesk_tickets.py --start-date 2025-01-01 --end-date 2025-02-27
   ```
   
Or, to analyze existing CSV files:

- For created tickets: `python analyze_tickets.py included_tickets.csv`
- For solved tickets: `python analyze_solved_tickets_final.py solved_tickets.csv`
- For mapping categories to tags: `python map_categories_to_tags.py solved_tickets.csv ticket-categories\&tags.csv`

## Results

### Created Tickets Classification
- **Accuracy**: 98.10% on our test dataset
- **Strengths**: No false negatives (tickets that should be included but were removed)
- **Approach**: Rule-based system considering multiple ticket attributes

### Solved Tickets Classification
- **Accuracy**: 100.00% on our test dataset
- **Strengths**: Perfect accuracy with a simple category-based approach
- **Approach**: Direct mapping of ticket categories to Include/Remove decisions

### Output Files
The scripts produce:
1. CSV files with an "Auto Include" column indicating classification results
2. Additional "Tag" column mapping categories to standardized Zendesk tags
3. "Reporting Tag" column with "include_in_reporting" or "exclude_from_reporting" tags

## Requirements

See `requirements.txt` for a list of dependencies.

## Troubleshooting

If you encounter Python environment issues:
1. Make sure you're using a clean Python environment
2. Install dependencies with `pip install -r requirements.txt`
3. Check that you're not running Python from within the NumPy source directory