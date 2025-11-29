#!/usr/bin/env python3
"""
🎫 Zendesk API Ticket Classifier 🎫

This script connects directly to your Zendesk account, 
retrieves tickets, classifies them, and updates them with a tag.

No more manual CSV exports - everything is automated!

Requirements:
- Python 3.6+
- requests library (install with: pip install requests)
"""

import os
import re
import sys
import json
import time
import base64
import datetime
from typing import Dict, List, Any, Tuple, Optional, Union
from collections import defaultdict
from pathlib import Path

try:
    import requests
except ImportError:
    print("Missing 'requests' library. Installing...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

try:
    from dotenv import load_dotenv
except ImportError:
    print("Missing 'python-dotenv' library. Installing...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "python-dotenv"])
    from dotenv import load_dotenv


# --------------------------------------------------
# Ticket Classification Logic
# --------------------------------------------------

def classify_ticket(ticket: Dict[str, Any], ticket_type: str = 'created') -> str:
    """
    Classify a Zendesk ticket as 'Include' or 'Remove' based on business rules.
    
    Args:
        ticket: Dictionary containing Zendesk ticket data
        ticket_type: Type of ticket classification ('created' or 'solved')
        
    Returns:
        'Include' or 'Remove'
    """
    # Extract key fields from Zendesk ticket format
    submitter_email = str(ticket.get('submitter_email', '')).lower()
    requester_email = str(ticket.get('requester_email', '')).lower()
    
    # Get first reply time - in Zendesk this is first_public_comment_time
    # Convert to minutes if it exists
    first_reply_time_str = ticket.get('first_public_comment_time')
    has_reply_time = bool(first_reply_time_str)
    
    # Get full resolution time if available
    full_resolution_time = ticket.get('full_resolution_time_in_minutes', {}).get('calendar', 0)
    has_resolution_time = bool(full_resolution_time)
    
    # Apply different rules based on ticket type
    if ticket_type == 'solved':
        # SOLVED TICKET CLASSIFICATION RULES
        
        # Extract more fields for solved tickets
        category = str(ticket.get('Category', ''))
        ticket_channel = str(ticket.get('Ticket channel', '')).lower()
        subject = str(ticket.get('Ticket subject', ''))
        is_merged = str(ticket.get('Closed by Merge', '')).lower() == 'true'
        
        # Rule S0: Always include certain critical categories regardless of other factors
        always_include_categories = [
            'Advanced Vault',
            'iFrame',
            'Gateways', 
            'Export',
            'Import',
            'Spreedly Account',
            'Billing',
            '3DS',
            'APMs',
            'Stored Credentials'
        ]
        
        for include_cat in always_include_categories:
            if include_cat in category:
                return 'Include'
        
        # Rule S1: Remove tickets where both emails from spreedly.com AND no resolution time AND no reply time
        # BUT only if not from API channel and not in specific categories
        if ('spreedly.com' in submitter_email and 
            'spreedly.com' in requester_email and 
            not has_resolution_time and
            not has_reply_time and
            ticket_channel != 'api'):  # API submissions often need inclusion
            return 'Remove'
        
        # Rule S2: Remove tickets in specific categories
        removal_categories_solved = [
            'Administrative',
            'Administrative::Prospect',
            'Autoresponder/Spam',
            'Customer Ticket Traction',
            'Notification: Spreedly',
            'Notifications: Gateway/Partner'
        ]
        
        # Check if ticket category matches any in the removal list
        for removal_cat in removal_categories_solved:
            if removal_cat in category:
                # Exception: If it has a significant first reply time, include it
                # This handles cases where support agents replied to messages in these categories
                if has_reply_time and ticket.get('First reply time (min)', 0) > 30:
                    return 'Include'
                return 'Remove'
        
        # Rule S3: Check for specific notification patterns in subject
        notification_patterns = [
            r'account updater',
            r'invitation to spreedly',
            r'webhook disabled',
            r'recurring billing notification',
            r'maintenance',
            r'verification pin',
            r'authentication'
        ]
        
        if any(re.search(pattern, subject, re.IGNORECASE) for pattern in notification_patterns):
            return 'Remove'
        
        # Rule S4: Handle merged tickets based on other criteria
        if is_merged:
            # For merged tickets, check if they look like customer communications
            if 'conversation with' in subject.lower():
                return 'Include'
            # Otherwise apply standard logic - which continues below
        
        # Default to Include for solved tickets if no removal rules match
        return 'Include'
    
    else:
        # CREATED TICKET CLASSIFICATION RULES
        
        # Rule 1: Always include tickets with First reply time (not blank)
        if has_reply_time:
            return 'Include'
        
        # Rule 2: Remove tickets where both requester and submitter contain spreedly.com AND no reply time
        if ('spreedly.com' in submitter_email and 
            'spreedly.com' in requester_email and 
            not has_reply_time):
            return 'Remove'
    
    # Rule 3: Remove automated notifications and system alerts
    automated_patterns = [
        r'do-not-reply@',
        r'noreply@',
        r'no-reply@',
        r'supportnoreply@',
        r'donotreply@',
        r'bot@',
        r'notifications?@',
        r'developer@authorize\.net',
        r'support\.northamerica@bambora\.com'
    ]
    
    notification_subjects = [
        r'verification pin',
        r'recurring billing notification'
    ]
    
    subject = str(ticket.get('subject', ''))
    
    is_automated = any(re.search(pattern, submitter_email, re.IGNORECASE) for pattern in automated_patterns)
    is_notification_subject = any(re.search(pattern, subject, re.IGNORECASE) for pattern in notification_subjects)
    
    if (is_automated or is_notification_subject) and not has_reply_time:
        return 'Remove'
    
    # Rule 4: Remove tickets with random character subjects (likely spam)
    spam_pattern = r'[a-zA-Z]{1,3}[a-zA-Z0-9_]{2,4}__IP_.+__[0-9OA-Za-z]+\+qun\d+'
    if re.search(spam_pattern, subject):
        return 'Remove'
    
    # Rule 5: Check for specific categories that indicate removal
    removal_categories = [
        'Autoresponder/Spam',
        'Notifications: Gateway/Partner'
    ]
    
    # In Zendesk, category is often stored as a tag or custom field
    # We'll check for both
    category = ''
    
    # Check custom fields first
    for field in ticket.get('custom_fields', []):
        if field.get('id') in [123456, 789012]:  # Replace with actual category field IDs
            category = str(field.get('value', ''))
            break
    
    # If not found in custom fields, try to extract from tags
    if not category:
        for tag in ticket.get('tags', []):
            # Use the first tag that looks like a category
            if ':' in tag or '_' in tag:
                category = tag
                break
    
    if category in removal_categories and not has_reply_time:
        return 'Remove'
    
    # Rule 6: Include tickets where requester != submitter (customer interaction)
    if submitter_email != requester_email:
        return 'Include'
    
    # Rule 7: Include all tickets with company organizations (not Individual User)
    organization_name = str(ticket.get('organization_name', ''))
    if organization_name and organization_name != 'Individual User':
        return 'Include'
    
    # Rule 8: Handle notifications from Spreedly
    if category == 'Notification: Spreedly' and not has_reply_time:
        return 'Remove'
    
    # Rule 9: Always include tickets in specific categories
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
    
    matches_include = any(inc_cat in category for inc_cat in include_categories)
    if matches_include:
        return 'Include'
    
    # Rule 10: Default handling for remaining tickets
    channel = str(ticket.get('via', {}).get('channel', ''))
    customer_comm = (
        channel in ['web', 'email', 'messaging', 'api'] and
        not re.search(r'Maintenance|Alert|ABU Registration|Account Updater', subject)
    )
    
    if customer_comm:
        return 'Include'
    else:
        return 'Remove'


# --------------------------------------------------
# Zendesk API Helper Functions
# --------------------------------------------------

class ZendeskAPI:
    def __init__(self, subdomain: str, email: str, token: str, verbose: bool = True):
        """Initialize the Zendesk API client."""
        self.subdomain = subdomain
        self.email = email
        self.token = token
        self.verbose = verbose
        self.base_url = f"https://{subdomain}.zendesk.com/api/v2"
        self.auth = (f"{email}/token", token)
        
        # Test the connection
        self.test_connection()
    
    def test_connection(self) -> bool:
        """Test the connection to Zendesk API."""
        try:
            response = requests.get(
                f"{self.base_url}/users/me.json",
                auth=self.auth
            )
            response.raise_for_status()
            if self.verbose:
                me = response.json()['user']
                print(f"✅ Connected to Zendesk as {me['name']} ({me['email']})")
            return True
        except Exception as e:
            print(f"❌ Failed to connect to Zendesk API: {e}")
            return False
    
    def get_tickets(self, search_query: Optional[str] = None, start_time: Optional[str] = None, 
                 end_time: Optional[str] = None, date_field: str = 'created') -> List[Dict[str, Any]]:
        """
        Get tickets from Zendesk API with optional date filtering.
        
        Args:
            search_query: Optional search query string (overrides other parameters if provided)
            start_time: Optional ISO format date string (YYYY-MM-DD)
            end_time: Optional ISO format date string (YYYY-MM-DD)
            date_field: Which date field to filter by ('created' or 'solved')
            
        Returns:
            List of ticket dictionaries
        """
        all_tickets = []
        
        # Use provided search query or build one from parameters
        if search_query:
            query = search_query
        else:
            # Build the query string
            query_parts = ["type:ticket"]
            if start_time:
                query_parts.append(f"{date_field}>={start_time}")
            if end_time:
                query_parts.append(f"{date_field}<={end_time}")
            
            # Join query parts
            query = " ".join(query_parts)
        
        # Set up pagination
        url = f"{self.base_url}/search.json"
        params = {
            "query": query,
            "sort_by": f"{date_field}_at",
            "sort_order": "desc"
        }
        
        if self.verbose:
            print(f"🔍 Searching for tickets...")
            if query:
                print(f"   Query: {query}")
        
        # Handle pagination
        while url:
            if self.verbose:
                print(f"   Fetching page of tickets...")
            
            response = requests.get(url, params=params, auth=self.auth)
            
            # Check for API errors
            if response.status_code != 200:
                print(f"❌ Error fetching tickets: {response.status_code}")
                print(response.text)
                break
            
            data = response.json()
            
            # Collect tickets from this page
            results = data.get('results', [])
            all_tickets.extend(results)
            
            # Check if there's a next page
            url = data.get('next_page')
            params = {}  # Clear params for next page as URL will include them
            
            # Rate limiting - Zendesk has limits of 400 requests per minute
            # Sleep a tiny bit to avoid hitting the rate limit
            time.sleep(0.05)
        
        if self.verbose:
            print(f"✅ Found {len(all_tickets)} tickets")
        
        # Enrich tickets with organization names and other data
        return self.enrich_tickets(all_tickets)
    
    def enrich_tickets(self, tickets: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Enrich ticket data with organization names, user emails, and other useful data.
        
        Args:
            tickets: List of ticket dictionaries from Zendesk API
            
        Returns:
            Enriched list of ticket dictionaries
        """
        if not tickets:
            return []
        
        if self.verbose:
            print(f"🔄 Enriching ticket data...")
        
        # Collect unique organization and user IDs
        org_ids = set()
        user_ids = set()
        
        for ticket in tickets:
            if ticket.get('organization_id'):
                org_ids.add(ticket['organization_id'])
            if ticket.get('requester_id'):
                user_ids.add(ticket['requester_id'])
            if ticket.get('submitter_id'):
                user_ids.add(ticket['submitter_id'])
        
        # Fetch organizations data
        orgs_map = {}
        if org_ids:
            for org_id in org_ids:
                try:
                    response = requests.get(
                        f"{self.base_url}/organizations/{org_id}.json",
                        auth=self.auth
                    )
                    response.raise_for_status()
                    org = response.json()['organization']
                    orgs_map[org_id] = org
                    # Rate limiting
                    time.sleep(0.05)
                except Exception as e:
                    if self.verbose:
                        print(f"   Warning: Could not fetch org {org_id}: {e}")
        
        # Fetch users data
        users_map = {}
        if user_ids:
            # Fetch in chunks to avoid too many API calls
            chunk_size = 100
            user_id_chunks = [list(user_ids)[i:i + chunk_size] for i in range(0, len(user_ids), chunk_size)]
            
            for chunk in user_id_chunks:
                ids_param = ",".join(str(uid) for uid in chunk)
                try:
                    response = requests.get(
                        f"{self.base_url}/users/show_many.json?ids={ids_param}",
                        auth=self.auth
                    )
                    response.raise_for_status()
                    users = response.json()['users']
                    for user in users:
                        users_map[user['id']] = user
                    # Rate limiting
                    time.sleep(0.1)
                except Exception as e:
                    if self.verbose:
                        print(f"   Warning: Could not fetch users: {e}")
        
        # Enrich tickets with org and user data
        for ticket in tickets:
            # Add organization name
            org_id = ticket.get('organization_id')
            if org_id and org_id in orgs_map:
                ticket['organization_name'] = orgs_map[org_id].get('name')
            
            # Add requester email
            req_id = ticket.get('requester_id')
            if req_id and req_id in users_map:
                ticket['requester_email'] = users_map[req_id].get('email')
            
            # Add submitter email
            sub_id = ticket.get('submitter_id')
            if sub_id and sub_id in users_map:
                ticket['submitter_email'] = users_map[sub_id].get('email')
        
        return tickets
    
    def tag_tickets(self, ticket_ids: List[int], tag: str, remove_tag: Optional[str] = None) -> bool:
        """
        Add a tag to multiple tickets.
        
        Args:
            ticket_ids: List of ticket IDs to tag
            tag: Tag to add
            remove_tag: Optional tag to remove
            
        Returns:
            True if successful, False otherwise
        """
        if not ticket_ids:
            return True
        
        if self.verbose:
            print(f"🏷️  Tagging {len(ticket_ids)} tickets with '{tag}'...")
        
        # Process in batches to avoid API limits
        batch_size = 100
        batches = [ticket_ids[i:i + batch_size] for i in range(0, len(ticket_ids), batch_size)]
        
        success = True
        for batch in batches:
            try:
                # Format the update data
                updates = []
                for ticket_id in batch:
                    update = {"id": ticket_id, "tags": [tag]}
                    
                    # If we need to remove a tag, we have to get the current tags first
                    if remove_tag:
                        # Get current ticket
                        response = requests.get(
                            f"{self.base_url}/tickets/{ticket_id}.json",
                            auth=self.auth
                        )
                        response.raise_for_status()
                        current_tags = response.json()['ticket'].get('tags', [])
                        # Remove the tag if it exists
                        if remove_tag in current_tags:
                            current_tags.remove(remove_tag)
                        # Add the new tag and update
                        current_tags.append(tag)
                        update["tags"] = current_tags
                
                    updates.append(update)
                
                # Make the batch update request
                response = requests.put(
                    f"{self.base_url}/tickets/update_many.json",
                    auth=self.auth,
                    json={"tickets": updates}
                )
                response.raise_for_status()
                
                # Rate limiting
                time.sleep(0.2)
                
                if self.verbose:
                    print(f"   Tagged batch of {len(batch)} tickets")
            
            except Exception as e:
                print(f"❌ Error tagging tickets: {e}")
                success = False
        
        return success


# --------------------------------------------------
# Main Application Logic
# --------------------------------------------------

def parse_date(date_str: str) -> str:
    """
    Parse a user-friendly date string into ISO format.
    
    Args:
        date_str: Date string in various formats (YYYY-MM-DD, MM/DD/YYYY, etc.)
        
    Returns:
        ISO formatted date string (YYYY-MM-DD)
    """
    # Handle "today", "yesterday", etc.
    if date_str.lower() == 'today':
        return datetime.date.today().isoformat()
    elif date_str.lower() == 'yesterday':
        return (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    elif date_str.lower() == 'lastweek':
        return (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    
    # Try common date formats
    formats = [
        '%Y-%m-%d',  # 2025-02-21
        '%m/%d/%Y',  # 02/21/2025
        '%m/%d/%y',  # 02/21/25
        '%b %d %Y',  # Feb 21 2025
        '%B %d %Y',  # February 21 2025
        '%d %b %Y',  # 21 Feb 2025
        '%d %B %Y',  # 21 February 2025
    ]
    
    for fmt in formats:
        try:
            dt = datetime.datetime.strptime(date_str, fmt)
            return dt.date().isoformat()
        except ValueError:
            continue
    
    # If no format works, return as is (Zendesk API will handle the error)
    return date_str


def load_env_config() -> Tuple[Dict[str, str], bool]:
    """
    Load configuration from .env file or guide user to create one.
    
    Returns:
        Tuple of (config dict, True if new config was created)
    """
    # Try to load from .env file
    dotenv_path = Path('.env')
    env_example_path = Path('.env-example')
    
    if dotenv_path.exists():
        # Load .env file
        load_dotenv(dotenv_path)
        
        # Get values from environment
        subdomain = os.getenv('ZENDESK_SUBDOMAIN')
        email = os.getenv('ZENDESK_EMAIL')
        token = os.getenv('ZENDESK_API_TOKEN')
        
        # Check if all values exist
        if subdomain and email and token:
            return {
                'subdomain': subdomain,
                'email': email,
                'token': token
            }, False
    
    # If .env doesn't exist or is incomplete, guide user to create one
    print("\n" + "="*70)
    print("🔑  First-time setup: Zendesk API credentials  🔑")
    print("="*70)
    
    # Check if .env-example exists, if not create it
    if not env_example_path.exists():
        with open(env_example_path, 'w') as f:
            f.write("""# Zendesk API Credentials
# Rename this file to .env and fill in your credentials

# Your Zendesk subdomain (example: company.zendesk.com -> enter "company" only)
ZENDESK_SUBDOMAIN=your_subdomain

# Your Zendesk email address
ZENDESK_EMAIL=your_email@example.com

# Your Zendesk API token (create in Admin > Channels > API)
ZENDESK_API_TOKEN=your_api_token
""")
    
    print("\nYour Zendesk API credentials are missing or incomplete.")
    print(f"Please set up a '.env' file based on the '.env-example' template.")
    print("\nInstructions:")
    print("1. Copy '.env-example' to '.env'")
    print("2. Edit '.env' and fill in your credentials")
    print("3. Run this script again\n")
    
    if input("Would you like to create .env file now? (y/n): ").lower() == 'y':
        # Ask for credentials
        print("\nPlease enter your Zendesk credentials:")
        subdomain = input("Zendesk subdomain (e.g., 'company' from company.zendesk.com): ")
        email = input("Zendesk email address: ")
        token = input("Zendesk API token: ")
        
        # Create .env file
        with open(dotenv_path, 'w') as f:
            f.write(f"""# Zendesk API Credentials
ZENDESK_SUBDOMAIN={subdomain}
ZENDESK_EMAIL={email}
ZENDESK_API_TOKEN={token}
""")
        
        print(f"\n✅ Credentials saved to {dotenv_path}")
        
        # Load the newly created .env file
        load_dotenv(dotenv_path)
        
        return {
            'subdomain': subdomain,
            'email': email,
            'token': token
        }, True
    else:
        print("\nExiting. Please set up your .env file before running again.")
        sys.exit(1)


def interactive_mode():
    """Run the script in interactive mode with a text-based menu."""
    # Load configuration
    config, is_new_config = load_env_config()
    
    # Print welcome message
    print("\n" + "="*70)
    print("🎫  ZENDESK TICKET CLASSIFIER  🎫")
    print("="*70)
    
    # Connect to Zendesk API
    print("\n🔌 Connecting to Zendesk API...")
    client = ZendeskAPI(
        subdomain=config['subdomain'],
        email=config['email'],
        token=config['token']
    )
    
    # Main menu loop
    while True:
        print("\n" + "-"*50)
        print("📋  MAIN MENU")
        print("-"*50)
        print("1. Classify tickets from last business week (Friday-Thursday)")
        print("2. Classify SOLVED tickets from last business week")
        print("3. Classify tickets from current quarter to date")
        print("4. Classify tickets from custom date range")
        print("5. Show stats for already classified tickets")
        print("6. Export classified tickets to CSV")
        print("7. Exit")
        
        choice = input("\nEnter your choice (1-7): ")
        
        if choice == '1':
            # Calculate last business week's dates (Friday-Thursday EST)
            today = datetime.date.today()
            # Get weekday (0=Monday, 1=Tuesday, ... 4=Friday, ... 6=Sunday)
            weekday = today.weekday()
            
            # Calculate days to last Friday (start of last business week)
            # If today is Friday (4), go back 7 days
            # If today is Saturday (5), go back 8 days
            # If today is Sunday (6), go back 9 days
            # If today is Monday (0), go back 3 days
            # If today is Tuesday (1), go back 4 days
            # If today is Wednesday (2), go back 5 days
            # If today is Thursday (3), go back 6 days
            days_to_last_friday = ((weekday + 3) % 7) + 7
            
            # Calculate last business week's Friday and Thursday
            last_friday = today - datetime.timedelta(days=days_to_last_friday)
            last_thursday = last_friday + datetime.timedelta(days=6)
            
            print(f"\n📅 Processing CREATED tickets from last business week:")
            print(f"   Friday {last_friday.strftime('%Y-%m-%d')} to Thursday {last_thursday.strftime('%Y-%m-%d')}")
            
            process_date_range(client, last_friday.isoformat(), last_thursday.isoformat(), date_field='created')
        
        elif choice == '2':
            # Calculate last business week's dates (Friday-Thursday EST) for SOLVED tickets
            today = datetime.date.today()
            weekday = today.weekday()
            days_to_last_friday = ((weekday + 3) % 7) + 7
            
            # Calculate last business week's Friday and Thursday
            last_friday = today - datetime.timedelta(days=days_to_last_friday)
            last_thursday = last_friday + datetime.timedelta(days=6)
            
            print(f"\n📅 Processing SOLVED tickets from last business week:")
            print(f"   Friday {last_friday.strftime('%Y-%m-%d')} to Thursday {last_thursday.strftime('%Y-%m-%d')}")
            
            process_date_range(client, last_friday.isoformat(), last_thursday.isoformat(), date_field='solved')
        
        elif choice == '3':
            # Classify tickets from current quarter to date
            today = datetime.date.today()
            
            # Determine the current quarter start date
            quarter = (today.month - 1) // 3 + 1
            quarter_start_month = (quarter - 1) * 3 + 1
            quarter_start_date = datetime.date(today.year, quarter_start_month, 1)
            
            print(f"\n📅 Processing tickets from Q{quarter} to date:")
            print(f"   {quarter_start_date.strftime('%Y-%m-%d')} to {today.strftime('%Y-%m-%d')}")
            
            process_date_range(client, quarter_start_date.isoformat(), today.isoformat())
        
        elif choice == '4':
            # Custom date range
            print("\n📅 Enter date range (YYYY-MM-DD format):")
            start_date = input("Start date: ")
            end_date = input("End date: ")
            
            # Ask for date field to filter by
            print("\nFilter tickets by:")
            print("1. Creation date")
            print("2. Solved date")
            date_field_choice = input("Enter choice (1/2): ")
            date_field = 'solved' if date_field_choice == '2' else 'created'
            
            try:
                start_iso = parse_date(start_date)
                end_iso = parse_date(end_date)
                process_date_range(client, start_iso, end_iso, date_field=date_field)
            except Exception as e:
                print(f"❌ Error parsing dates: {e}")
        
        elif choice == '5':
            # Show stats for already classified tickets
            print("\n🔍 Searching for previously classified tickets...")
            include_tickets = client.get_tickets(search_query="type:ticket tags:include_in_reporting")
            exclude_tickets = client.get_tickets(search_query="type:ticket tags:exclude_from_reporting")
            
            print("\n📊 CLASSIFICATION STATISTICS")
            print(f"Included tickets: {len(include_tickets)}")
            print(f"Excluded tickets: {len(exclude_tickets)}")
            print(f"Total classified: {len(include_tickets) + len(exclude_tickets)}")
            
            if include_tickets:
                print("\nMost recent included tickets:")
                for i, ticket in enumerate(include_tickets[:5]):
                    print(f"  {i+1}. #{ticket['id']} - {ticket['subject']}")
        
        elif choice == '6':
            # Export to CSV
            export_to_csv(client)
        
        elif choice == '7':
            print("\n👋 Goodbye!")
            break
        
        else:
            print("\n❌ Invalid choice, please try again.")


def process_date_range(client, start_date, end_date, date_field='created'):
    """Process and classify tickets within a date range."""
    field_display = "created" if date_field == "created" else "solved"
    print(f"\n🔍 Fetching tickets {field_display} from {start_date} to {end_date}...")
    
    # Get tickets from the date range
    tickets = client.get_tickets(start_time=start_date, end_time=end_date, date_field=date_field)
    
    if not tickets:
        print("❌ No tickets found in this date range.")
        return
    
    # Classify tickets
    ticket_type = 'solved' if date_field == 'solved' else 'created'
    print(f"🎯 Classifying {len(tickets)} {ticket_type} tickets...")
    include_tickets = []
    exclude_tickets = []
    
    for ticket in tickets:
        classification = classify_ticket(ticket, ticket_type=ticket_type)
        if classification == 'Include':
            include_tickets.append(ticket)
        else:
            exclude_tickets.append(ticket)
    
    print(f"\n📊 CLASSIFICATION RESULTS FOR {ticket_type.upper()} TICKETS")
    print(f"Tickets to include: {len(include_tickets)} ({len(include_tickets)/len(tickets)*100:.1f}%)")
    print(f"Tickets to exclude: {len(exclude_tickets)} ({len(exclude_tickets)/len(tickets)*100:.1f}%)")
    
    # Ask if user wants to tag the tickets
    choice = input("\nDo you want to tag these tickets in Zendesk? (y/n): ")
    if choice.lower() == 'y':
        include_ids = [t['id'] for t in include_tickets]
        exclude_ids = [t['id'] for t in exclude_tickets]
        
        # Tag the tickets
        if include_ids:
            client.tag_tickets(include_ids, "include_in_reporting", "exclude_from_reporting")
        if exclude_ids:
            client.tag_tickets(exclude_ids, "exclude_from_reporting", "include_in_reporting")
        
        print("✅ Tickets have been tagged in Zendesk!")
    else:
        print("Tickets were not tagged.")
        
    return include_tickets, exclude_tickets


def export_to_csv(client):
    """Export classified tickets to CSV files."""
    print("\n📥 Exporting classified tickets to CSV...")
    
    # Ask for date range
    print("\n📅 Enter date range for export (YYYY-MM-DD format):")
    start_date = input("Start date (or leave blank for all time): ")
    end_date = input("End date (or leave blank for today): ")
    
    # Ask for date field to filter by
    print("\nFilter tickets by:")
    print("1. Creation date")
    print("2. Solved date")
    date_field_choice = input("Enter choice (1/2): ")
    date_field = 'solved' if date_field_choice == '2' else 'created'
    
    try:
        # Parse dates if provided
        start_iso = parse_date(start_date) if start_date else None
        end_iso = parse_date(end_date) if end_date else datetime.date.today().isoformat()
        
        # Build queries
        include_query = "tags:include_in_reporting"
        exclude_query = "tags:exclude_from_reporting"
        
        if start_iso:
            include_query += f" {date_field}>={start_iso}"
            exclude_query += f" {date_field}>={start_iso}"
        
        if end_iso:
            include_query += f" {date_field}<={end_iso}"
            exclude_query += f" {date_field}<={end_iso}"
        
        print(f"🔍 Searching for included tickets ({date_field} date)...")
        include_tickets = client.get_tickets(search_query=include_query)
        
        print(f"🔍 Searching for excluded tickets ({date_field} date)...")
        exclude_tickets = client.get_tickets(search_query=exclude_query)
        
        if not include_tickets and not exclude_tickets:
            print("❌ No classified tickets found in this date range.")
            return
        
        # Create filenames
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        include_file = f"zendesk_included_tickets_{timestamp}.csv"
        exclude_file = f"zendesk_excluded_tickets_{timestamp}.csv"
        
        # Write include tickets to CSV
        if include_tickets:
            write_tickets_to_csv(include_tickets, include_file)
            print(f"✅ {len(include_tickets)} included tickets exported to {include_file}")
        
        # Write exclude tickets to CSV
        if exclude_tickets:
            write_tickets_to_csv(exclude_tickets, exclude_file)
            print(f"✅ {len(exclude_tickets)} excluded tickets exported to {exclude_file}")
    
    except Exception as e:
        print(f"❌ Error exporting tickets: {e}")


def write_tickets_to_csv(tickets, filename):
    """Write ticket data to a CSV file."""
    # Define the fields to include
    fields = [
        'id', 'subject', 'created_at', 'updated_at', 'status', 'requester_email',
        'submitter_email', 'organization_name', 'tags'
    ]
    
    # Create the CSV
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        # Get all possible fieldnames from all tickets
        all_fields = set(fields)
        for ticket in tickets:
            all_fields.update(ticket.keys())
        
        # Create writer and write header
        writer = csv.DictWriter(f, fieldnames=all_fields)
        writer.writeheader()
        
        # Write ticket data
        for ticket in tickets:
            # Convert tags list to string
            if 'tags' in ticket and isinstance(ticket['tags'], list):
                ticket['tags'] = ', '.join(ticket['tags'])
            
            writer.writerow(ticket)


def command_line_mode(args):
    """Run the script in command line mode with arguments."""
    # Parse command line arguments
    import argparse
    parser = argparse.ArgumentParser(description='Zendesk Ticket Classifier')
    subparsers = parser.add_subparsers(dest='command', help='Command to run')
    
    # Classify command
    classify_parser = subparsers.add_parser('classify', help='Classify tickets')
    classify_parser.add_argument('--start', help='Start date (YYYY-MM-DD)')
    classify_parser.add_argument('--end', help='End date (YYYY-MM-DD)')
    classify_parser.add_argument('--tag', action='store_true', help='Tag tickets in Zendesk')
    
    # Export command
    export_parser = subparsers.add_parser('export', help='Export classified tickets')
    export_parser.add_argument('--start', help='Start date (YYYY-MM-DD)')
    export_parser.add_argument('--end', help='End date (YYYY-MM-DD)')
    
    # Stats command
    subparsers.add_parser('stats', help='Show classification statistics')
    
    # Parse arguments
    parsed_args = parser.parse_args(args)
    
    # If no command specified, show help and exit
    if not parsed_args.command:
        parser.print_help()
        return 1
    
    # Load configuration
    config, is_new_config = load_env_config()
    
    # Connect to Zendesk API
    print("\n🔌 Connecting to Zendesk API...")
    client = ZendeskAPI(
        subdomain=config['subdomain'],
        email=config['email'],
        token=config['token']
    )
    
    # Execute command
    if parsed_args.command == 'classify':
        start_date = parse_date(parsed_args.start) if parsed_args.start else None
        end_date = parse_date(parsed_args.end) if parsed_args.end else None
        process_date_range(client, start_date, end_date)
    
    elif parsed_args.command == 'export':
        # TODO: Implement export command
        pass
    
    elif parsed_args.command == 'stats':
        # TODO: Implement stats command
        pass
    
    return 0


def main():
    """Main entry point for the script."""
    # Check if running in command line mode or interactive mode
    if len(sys.argv) > 1:
        return command_line_mode(sys.argv[1:])
    else:
        interactive_mode()
        return 0


if __name__ == "__main__":
    sys.exit(main())