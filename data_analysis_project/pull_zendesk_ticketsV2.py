#!/usr/bin/env python3
"""
Zendesk Ticket Puller and Classifier

This script pulls both created and solved tickets from Zendesk for a specified date range,
runs our classification logic on them, and exports the results to CSV files.

Usage:
python3 pull_zendesk_tickets.py --start-date 2025-02-21 --end-date 2025-02-27
"""

import os
import argparse
import requests
import pandas as pd
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import sys
from dotenv import load_dotenv

# Import our classification functions
sys.path.append('.')
from src.data_processor import categorize_tickets as categorize_created_tickets
from analyze_solved_tickets_final import categorize_tickets_final as categorize_solved_tickets
from clean_zendesk_data import classify_zendesk_tickets


def load_zendesk_credentials() -> Tuple[str, str, str]:
    """
    Load Zendesk credentials from environment variables or .env file.
    
    Returns:
        Tuple of (subdomain, email, api_token)
    """
    # Try to load from .env file if it exists
    if os.path.exists('.env'):
        load_dotenv()
    
    # Get credentials from environment
    subdomain = os.getenv('ZENDESK_SUBDOMAIN')
    email = os.getenv('ZENDESK_EMAIL')
    api_token = os.getenv('ZENDESK_API_TOKEN')
    
    # Validate credentials
    if not all([subdomain, email, api_token]):
        raise ValueError(
            "Missing Zendesk credentials. Set ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, "
            "and ZENDESK_API_TOKEN environment variables or create a .env file."
        )
    
    # Print credential info for debugging (without revealing the full API token)
    print("\nZendesk Credentials:")
    print(f"  Subdomain: {subdomain}")
    print(f"  Email: {email}")
    print(f"  API Token: {api_token[:3]}{'*' * (len(api_token) - 6)}{api_token[-3:] if len(api_token) > 6 else ''}")
    
    return subdomain, email, api_token


class ZendeskClient:
    """Client for interacting with the Zendesk API."""
    
    def __init__(self, subdomain: str, email: str, api_token: str):
        """
        Initialize the Zendesk client.
        
        Args:
            subdomain: Zendesk subdomain (e.g., 'mycompany' for mycompany.zendesk.com)
            email: Zendesk email
            api_token: Zendesk API token
        """
        # Make sure the subdomain doesn't already include .zendesk.com
        if '.zendesk.com' in subdomain:
            # Extract just the subdomain part
            subdomain = subdomain.split('.')[0]
        
        self.base_url = f"https://{subdomain}.zendesk.com/api/v2"
        self.auth = (f"{email}/token", api_token)
        
        # Print connection info for debugging
        print(f"Connecting to Zendesk API at {self.base_url}")
        print(f"Using authentication: {email}/token (API token hidden)")
        
        # Verify connection
        try:
            response = requests.get(f"{self.base_url}/users/me.json", auth=self.auth)
            response.raise_for_status()  # Will raise an exception for 4XX/5XX responses
        except requests.exceptions.RequestException as e:
            print(f"Error connecting to Zendesk: {e}")
            print(f"Please check your credentials and network connection.")
            raise ConnectionError(f"Failed to connect to Zendesk API: {str(e)}")
        
        self.user_info = response.json()['user']
        print(f"Connected to Zendesk as {self.user_info['name']} ({self.user_info['email']})")
    
    def get_tickets(
        self, 
        start_date: str, 
        end_date: str, 
        date_field: str = 'created'
    ) -> List[Dict]:
        """
        Get tickets from Zendesk within a date range using cursor-based pagination.
        
        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            date_field: Field to filter by ('created' or 'solved')
            
        Returns:
            List of ticket dictionaries
        """
        print(f"Fetching {date_field} tickets from {start_date} to {end_date}...")
        
        # Build the search query
        query = f"type:ticket {date_field}>={start_date} {date_field}<={end_date}"
        
        # Initialize variables for cursor pagination
        all_tickets = []
        page = 1
        cursor = None
        requests_made = 0
        start_time = time.time()
        
        while True:
            # Check rate limits (700 requests per minute)
            if requests_made >= 700:
                elapsed = time.time() - start_time
                if elapsed < 60:
                    sleep_time = 60 - elapsed
                    print(f"Rate limit reached. Sleeping for {sleep_time:.1f} seconds...")
                    time.sleep(sleep_time)
                requests_made = 0
                start_time = time.time()
            
            # Build request parameters
            url = f"{self.base_url}/search.json"
            params = {
                "query": query,
                "per_page": 100,  # Maximum allowed by Zendesk
                "sort_by": f"{date_field}_at",
                "sort_order": "asc"
            }
            
            if cursor:
                params['cursor'] = cursor
            
            # Make the request
            print(f"  Fetching page {page}...")
            response = requests.get(url, params=params, auth=self.auth)
            requests_made += 1
            
            # Handle rate limit responses
            if response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 60))
                print(f"Rate limited. Waiting {retry_after} seconds...")
                time.sleep(retry_after)
                continue
            
            # Handle other errors
            if response.status_code != 200:
                print(f"Error fetching tickets: {response.status_code}")
                print(response.text)
                break
            
            # Process the response
            data = response.json()
            tickets = data.get('results', [])
            all_tickets.extend(tickets)
            
            # Get the next cursor
            cursor = data.get('after_cursor')
            if not cursor:
                break
            
            page += 1
            
            # Implement a small delay between requests (recommended by Zendesk)
            time.sleep(0.1)
            
            # Optional: print progress
            print(f"    Retrieved {len(all_tickets)} tickets so far...")
        
        print(f"Retrieved {len(all_tickets)} tickets total")
        return all_tickets
    
    def get_ticket_fields(self) -> Dict[int, str]:
        """
        Get all ticket field names and IDs for custom fields.
        
        Returns:
            Dictionary mapping field IDs to names
        """
        response = requests.get(f"{self.base_url}/ticket_fields.json", auth=self.auth)
        if response.status_code != 200:
            raise ConnectionError(f"Failed to get ticket fields: {response.text}")
        
        fields = response.json()['ticket_fields']
        return {field['id']: field['title'] for field in fields}
    
    def get_organizations(self) -> Dict[int, str]:
        """
        Get all organizations.
        
        Returns:
            Dictionary mapping organization IDs to names
        """
        all_orgs = {}
        url = f"{self.base_url}/organizations.json"
        
        while url:
            response = requests.get(url, auth=self.auth)
            if response.status_code != 200:
                raise ConnectionError(f"Failed to get organizations: {response.text}")
            
            data = response.json()
            orgs = data.get('organizations', [])
            
            for org in orgs:
                all_orgs[org['id']] = org['name']
            
            url = data.get('next_page')
            time.sleep(0.5)  # Rate limiting
        
        return all_orgs
    
    def get_users(self, user_ids: List[int]) -> Dict[int, Dict]:
        """
        Get user details for a list of user IDs.
        
        Args:
            user_ids: List of user IDs to fetch
            
        Returns:
            Dictionary mapping user IDs to user details
        """
        # Zendesk has a limit on how many IDs we can request at once
        chunk_size = 100
        all_users = {}
        
        # Split into chunks
        for i in range(0, len(user_ids), chunk_size):
            chunk = user_ids[i:i + chunk_size]
            ids_param = ",".join(str(uid) for uid in chunk)
            
            url = f"{self.base_url}/users/show_many.json?ids={ids_param}"
            response = requests.get(url, auth=self.auth)
            
            if response.status_code != 200:
                print(f"Error fetching users: {response.status_code}")
                print(response.text)
                continue
            
            users = response.json().get('users', [])
            for user in users:
                all_users[user['id']] = user
            
            time.sleep(0.5)  # Rate limiting
        
        return all_users


def process_zendesk_tickets(
    tickets: List[Dict], 
    fields: Dict[int, str], 
    orgs: Dict[int, str], 
    users: Dict[int, Dict],
    date_field: str = 'created'
) -> pd.DataFrame:
    """
    Process Zendesk ticket data into a consistent DataFrame format.
    
    Args:
        tickets: List of Zendesk ticket dictionaries
        fields: Dictionary mapping field IDs to names
        orgs: Dictionary mapping organization IDs to names
        users: Dictionary mapping user IDs to user details
        date_field: Field used for date filtering ('created' or 'solved')
        
    Returns:
        DataFrame with consistent column structure
    """
    # Debug: Print a sample ticket to understand the structure
    if tickets:
        print(f"\nDEBUG: Sample {date_field} ticket fields:")
        sample_ticket = tickets[0]
        print(f"  has 'solved_at': {'solved_at' in sample_ticket}")
        print(f"  has 'created_at': {'created_at' in sample_ticket}")
        if 'solved_at' in sample_ticket:
            print(f"  solved_at value: {sample_ticket['solved_at']}")
        if 'created_at' in sample_ticket:
            print(f"  created_at value: {sample_ticket['created_at']}")
        
    # Extract ticket data
    processed_tickets = []
    
    for ticket in tickets:
        # Basic ticket information
        ticket_data = {
            'Ticket ID': ticket['id'],
            'Ticket subject': ticket['subject'],
            'Tags': ' '.join(ticket.get('tags', [])),
        }
        
        # Handle date fields correctly for created and solved tickets
        if date_field == 'created':
            ticket_data['Ticket created - Date'] = ticket.get('created_at', '')[:10]
        else:  # solved
            ticket_data['Ticket solved - Date'] = ticket.get('solved_at', '')[:10]
        
        # Handle custom fields
        custom_fields = {}
        for field in ticket.get('custom_fields', []):
            if field['id'] in fields and field['value'] is not None:
                custom_fields[fields[field['id']]] = field['value']
        
        # Look for 'Category' in custom fields
        if 'Category' in custom_fields:
            ticket_data['Category'] = custom_fields['Category']
        
        # Organization name
        if ticket.get('organization_id') and ticket['organization_id'] in orgs:
            ticket_data['Ticket organization name'] = orgs[ticket['organization_id']]
        else:
            ticket_data['Ticket organization name'] = None
        
        # User information
        if ticket.get('requester_id') and ticket['requester_id'] in users:
            ticket_data['Requester email'] = users[ticket['requester_id']].get('email')
        else:
            ticket_data['Requester email'] = None
            
        if ticket.get('submitter_id') and ticket['submitter_id'] in users:
            ticket_data['Submitter email'] = users[ticket['submitter_id']].get('email')
        else:
            ticket_data['Submitter email'] = None
        
        # Check if requester and submitter match
        ticket_data['Requester|Submitter Match'] = (
            ticket_data['Requester email'] == ticket_data['Submitter email']
        )
        
        # Channel information
        ticket_data['Ticket channel'] = ticket.get('via', {}).get('channel', '')
        
        # Handle metrics (if available)
        metrics = ticket.get('metric', {})
        if metrics:
            # Convert to minutes and hours with default values
            ticket_data['Full resolution time (hrs)'] = (
                metrics.get('first_resolution_time_in_minutes', {}).get('calendar', 0) / 60
            )
            ticket_data['First reply time (min)'] = (
                metrics.get('reply_time_in_minutes', {}).get('calendar', 0)
            )
        else:
            ticket_data['Full resolution time (hrs)'] = 0
            ticket_data['First reply time (min)'] = 0
        
        # Add the processed ticket
        processed_tickets.append(ticket_data)
    
    # Convert to DataFrame
    df = pd.DataFrame(processed_tickets)
    
    # Add date fields in standard format
    date_column = 'Ticket created - Date' if date_field == 'created' else 'Ticket solved - Date'
    if date_column in df.columns:
        df[date_column] = pd.to_datetime(df[date_column], errors='coerce').dt.strftime('%Y-%m-%d')
    
    # Add reporting column names for consistency
    if date_field == 'created':
        df['Created: Include vs Remove'] = None  # Will be filled by the classifier
    else:
        df['Solved: Include vs Remove'] = None  # Will be filled by the classifier
    
    return df


def main():
    """Main entry point for the script."""
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Pull and classify Zendesk tickets')
    parser.add_argument('--start-date', '-s', required=True, help='Start date (YYYY-MM-DD)')
    parser.add_argument('--end-date', '-e', required=True, help='End date (YYYY-MM-DD)')
    parser.add_argument('--created-output', default='zendesk_created_tickets.csv', 
                        help='Output file for created tickets')
    parser.add_argument('--solved-output', default='zendesk_solved_tickets.csv',
                        help='Output file for solved tickets')
    
    args = parser.parse_args()
    
    try:
        # Load Zendesk credentials
        subdomain, email, api_token = load_zendesk_credentials()
        
        # Initialize the Zendesk client
        client = ZendeskClient(subdomain, email, api_token)
        
        # Get ticket fields for custom field mapping
        print("Fetching ticket fields...")
        fields = client.get_ticket_fields()
        
        # Get organizations
        print("Fetching organizations...")
        orgs = client.get_organizations()
        
        # Get tickets created in the date range
        created_tickets = client.get_tickets(args.start_date, args.end_date, 'created')
        
        # Get tickets solved in the date range
        solved_tickets = client.get_tickets(args.start_date, args.end_date, 'solved')
        
        # Get all user IDs from both sets of tickets
        user_ids = set()
        for ticket in created_tickets + solved_tickets:
            if ticket.get('requester_id'):
                user_ids.add(ticket['requester_id'])
            if ticket.get('submitter_id'):
                user_ids.add(ticket['submitter_id'])
        
        # Get user details
        print(f"Fetching details for {len(user_ids)} users...")
        users = client.get_users(list(user_ids))
        
        # Process tickets into consistent DataFrame format
        created_df = process_zendesk_tickets(created_tickets, fields, orgs, users, 'created')
        solved_df = process_zendesk_tickets(solved_tickets, fields, orgs, users, 'solved')
        
        # Apply classifiers
        print("\nApplying classifiers...")
        
        # Use our special classifier that ensures all required columns exist
        
        # Classify created tickets using our adapter
        print("Classifying created tickets...")
        created_df_classified = classify_zendesk_tickets(
            created_df, 
            categorize_created_tickets,
            date_field='created'
        )
        
        # Classify solved tickets using our adapter
        print("Classifying solved tickets...")
        solved_df_classified = classify_zendesk_tickets(
            solved_df, 
            categorize_solved_tickets,
            date_field='solved'
        )
        
        # Save results
        created_df_classified.to_csv(args.created_output, index=False)
        solved_df_classified.to_csv(args.solved_output, index=False)
        
        print(f"\nSaved {len(created_df_classified)} created tickets to {args.created_output}")
        print(f"Saved {len(solved_df_classified)} solved tickets to {args.solved_output}")
        
        # Print classification summaries
        print("\nCreated Tickets Classification:")
        include_count = sum(created_df_classified['Auto Include'] == 'Include')
        exclude_count = sum(created_df_classified['Auto Include'] == 'Remove')
        print(f"  Include: {include_count} ({include_count/len(created_df_classified)*100:.1f}%)")
        print(f"  Remove: {exclude_count} ({exclude_count/len(created_df_classified)*100:.1f}%)")
        
        print("\nSolved Tickets Classification:")
        include_count = sum(solved_df_classified['Auto Include'] == 'Include')
        exclude_count = sum(solved_df_classified['Auto Include'] == 'Remove')
        print(f"  Include: {include_count} ({include_count/len(solved_df_classified)*100:.1f}%)")
        print(f"  Remove: {exclude_count} ({exclude_count/len(solved_df_classified)*100:.1f}%)")
        
    except Exception as e:
        print(f"Error: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())