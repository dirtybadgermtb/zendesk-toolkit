"""
Tests for the data_processor module.
"""

import os
import pytest
import pandas as pd
import numpy as np
from pandas.testing import assert_frame_equal
import sys

# Add the src directory to the path so we can import the modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.data_processor import (
    load_data, clean_data, feature_engineering, split_data,
    categorize_tickets, evaluate_ticket_classification, get_misclassified_tickets,
    process_zendesk_tickets
)


@pytest.fixture
def sample_data():
    """Create a sample DataFrame for testing."""
    return pd.DataFrame({
        'feature1': [1.0, 2.0, 3.0, 4.0, 5.0],
        'feature2': [10.0, 20.0, 30.0, 40.0, 50.0],
        'target': [0, 1, 0, 1, 0]
    })


@pytest.fixture
def sample_data_with_na():
    """Create a sample DataFrame with missing values for testing."""
    return pd.DataFrame({
        'feature1': [1.0, np.nan, 3.0, 4.0, 5.0],
        'feature2': [10.0, 20.0, np.nan, 40.0, 50.0],
        'target': [0, 1, 0, 1, 0]
    })


@pytest.fixture
def sample_ticket_data():
    """Create a sample DataFrame with ticket data for testing."""
    return pd.DataFrame({
        'Ticket ID': [1, 2, 3, 4, 5, 6],
        'Ticket subject': [
            'Customer question', 
            '[Spreedly Account Updater] Results received', 
            'Payment issue', 
            'aFbYz__IP_____dXq___3OO+qun1026743780', 
            'Login problem',
            'Technical question'
        ],
        'Submitter email': [
            'support@company.com', 
            'do-not-reply@spreedly.com', 
            'agent@spreedly.com', 
            'spam@qq.com', 
            'admin@spreedly.com',
            'agent@spreedly.com'
        ],
        'Requester email': [
            'customer@example.com', 
            'do-not-reply@spreedly.com', 
            'customer@example.com', 
            'spam@qq.com', 
            'customer@example.com',
            'admin@spreedly.com'
        ],
        'First reply time (min)': [10, np.nan, 15, np.nan, np.nan, np.nan],
        'Ticket organization name': [
            'Example Corp', 
            'Spreedly', 
            'Client Company', 
            'Individual User', 
            'Example Corp',
            'Spreedly'
        ],
        'Category': [
            'Billing', 
            'Notification: Spreedly', 
            'Payment Method Distribution', 
            'Autoresponder/Spam', 
            'MFA',
            'Customer Ticket Traction'
        ],
        'Ticket channel': ['Email', 'Email', 'Web', 'Web', 'Email', 'Email'],
        'Created: Include vs Remove': [
            'Include', 
            'Remove', 
            'Include', 
            'Remove', 
            'Include',
            'Include'
        ]
    })


def test_load_data(tmp_path, sample_data):
    """Test the load_data function."""
    # Create a temporary CSV file
    file_path = tmp_path / "test_data.csv"
    sample_data.to_csv(file_path, index=False)
    
    # Load the data
    result = load_data(str(file_path))
    
    # Check that the loaded data is correct
    assert_frame_equal(result, sample_data)


def test_load_data_file_not_found():
    """Test that load_data raises FileNotFoundError for nonexistent files."""
    with pytest.raises(FileNotFoundError):
        load_data("nonexistent_file.csv")


def test_clean_data_tickets(sample_ticket_data):
    """Test the clean_data function with ticket data."""
    result = clean_data(sample_ticket_data)
    
    # Check that email fields are lowercase
    assert all(result['Submitter email'] == sample_ticket_data['Submitter email'].str.lower())
    assert all(result['Requester email'] == sample_ticket_data['Requester email'].str.lower())
    
    # Check that First reply time is properly converted
    assert pd.api.types.is_numeric_dtype(result['First reply time (min)'])


def test_split_data(sample_data):
    """Test the split_data function."""
    X_train, X_test, y_train, y_test = split_data(sample_data, "target", test_size=0.4, random_state=42)
    
    # Check the shapes of the splits
    assert X_train.shape[0] == 3  # 60% of 5 = 3
    assert X_test.shape[0] == 2   # 40% of 5 = 2
    assert y_train.shape[0] == 3
    assert y_test.shape[0] == 2
    
    # Check that the target column is not in X
    assert "target" not in X_train.columns
    assert "target" not in X_test.columns


def test_categorize_tickets(sample_ticket_data):
    """Test the categorize_tickets function."""
    cleaned_data = clean_data(sample_ticket_data)
    result = categorize_tickets(cleaned_data)
    
    # Check that the Auto Include column was added
    assert 'Auto Include' in result.columns
    
    # Check specific rules:
    
    # Rule 1: First reply time not blank -> Include
    assert result.loc[0, 'Auto Include'] == 'Include'  # Has reply time
    assert result.loc[2, 'Auto Include'] == 'Include'  # Has reply time
    
    # Rule 2: Both emails spreedly.com + blank reply time -> Remove
    assert result.loc[5, 'Auto Include'] == 'Remove'   # Both spreedly emails, blank reply
    
    # Rule 3: Automated notifications -> Remove
    assert result.loc[1, 'Auto Include'] == 'Remove'   # do-not-reply email
    
    # Rule 4: Random character subjects (spam) -> Remove
    assert result.loc[3, 'Auto Include'] == 'Remove'   # Spam pattern in subject
    
    # Rule 5: Categories that always indicate removal
    assert result.loc[3, 'Auto Include'] == 'Remove'   # Autoresponder/Spam category
    
    # Rule 7: Include tickets with company organization + blank reply time
    assert result.loc[4, 'Auto Include'] == 'Include'  # Has org, blank reply


def test_evaluate_ticket_classification(sample_ticket_data):
    """Test the evaluate_ticket_classification function."""
    # Make a copy and add Auto Include column matching the ground truth
    df = sample_ticket_data.copy()
    df['Auto Include'] = df['Created: Include vs Remove']
    
    # One prediction is wrong
    df.loc[0, 'Auto Include'] = 'Remove'  # Should be Include
    
    metrics = evaluate_ticket_classification(df)
    
    # Check that metrics are calculated correctly
    assert metrics['total_samples'] == 6
    assert metrics['correct_predictions'] == 5
    assert metrics['accuracy'] == 5/6
    assert metrics['true_include'] == 3
    assert metrics['false_include'] == 0
    assert metrics['true_remove'] == 2
    assert metrics['false_remove'] == 1


def test_get_misclassified_tickets(sample_ticket_data):
    """Test the get_misclassified_tickets function."""
    # Make a copy and add Auto Include column with some misclassifications
    df = sample_ticket_data.copy()
    df['Auto Include'] = df['Created: Include vs Remove'].copy()
    
    # Add some misclassifications
    df.loc[0, 'Auto Include'] = 'Remove'  # Should be Include
    df.loc[3, 'Auto Include'] = 'Include'  # Should be Remove
    
    should_include, should_remove = get_misclassified_tickets(df)
    
    # Check the results
    assert len(should_include) == 1
    assert should_include.iloc[0]['Ticket ID'] == 1
    
    assert len(should_remove) == 1
    assert should_remove.iloc[0]['Ticket ID'] == 4


def test_process_zendesk_tickets(tmp_path, sample_ticket_data):
    """Test the process_zendesk_tickets function."""
    # Create temporary input and output files
    input_file = tmp_path / "test_tickets.csv"
    output_file = tmp_path / "test_output.csv"
    
    sample_ticket_data.to_csv(input_file, index=False)
    
    # Process the tickets
    metrics = process_zendesk_tickets(str(input_file), str(output_file))
    
    # Check that the output file was created
    assert os.path.exists(output_file)
    
    # Load and check the output
    result = pd.read_csv(output_file)
    
    # Check that the Auto Include column exists
    assert 'Auto Include' in result.columns
    
    # Check metrics were calculated
    assert 'accuracy' in metrics
    assert 'correct_predictions' in metrics
    assert 'total_samples' in metrics