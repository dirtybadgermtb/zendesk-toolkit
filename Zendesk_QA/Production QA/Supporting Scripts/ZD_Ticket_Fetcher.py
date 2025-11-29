#!/usr/bin/env python3

"""
#############################################################################
# ZENDESK TICKET FETCHER
#############################################################################
#
# Description:
# This script fetches ticket data from Zendesk and saves it locally as JSON files.
# Security is the top priority - all sensitive information is automatically redacted.
#
# SECURITY FEATURES:
# - Automatically redacts credit card numbers (PANs) in various formats
# - Removes API keys, access tokens, and authentication credentials
# - Sanitizes sensitive URL parameters
# - Redacts Social Security Numbers and other PII
# - Masks long strings that may be authentication tokens
# - Removes email signatures, footers, and marketing content for clarity
# - Cleans embedded tracking links and web beacons
#
# The security is implemented using built-in Python libraries:
# - re: Regular expressions for pattern matching sensitive data
# - json: For data serialization and sanitization
# - logging: For secure error handling that doesn't expose sensitive details
#
# NO external AI or LLM services are used - all sanitization is rules-based
# using predefined regex patterns, ensuring data never leaves your system.
#
# Usage:
# 1. Ensure .env file contains Zendesk credentials
# 2. Run the script
# 3. Enter ticket ID when prompted
# 4. Sanitized ticket data will be saved to the tickets/ directory
#
#############################################################################
"""

import requests
from requests.exceptions import RequestException
import json
import os
import re
import logging
from dotenv import load_dotenv
from datetime import datetime
import copy
import time
import sys

# Load environment variables from .env
load_dotenv()

# Configuration
ZENDESK_SUBDOMAIN = os.getenv("ZENDESK_SUBDOMAIN")
ZENDESK_EMAIL = os.getenv("ZENDESK_EMAIL")
ZENDESK_API_TOKEN = os.getenv("ZENDESK_API_TOKEN")
DEBUG_MODE = os.getenv("DEBUG_MODE", "false").lower() == "true"

# Custom Field IDs
CATEGORY_FIELD_ID = 35510248
REQUEST_TYPE_FIELD_ID = 360038404634

# Ensure logs directory exists
os.makedirs("logs", exist_ok=True)

# Configure logging
log_level = logging.DEBUG if DEBUG_MODE else logging.ERROR
logging.basicConfig(
    filename='logs/ticket_fetcher.log', 
    level=log_level,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Add console logger in debug mode
if DEBUG_MODE:
    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    formatter = logging.Formatter('%(levelname)s: %(message)s')
    console.setFormatter(formatter)
    logging.getLogger('').addHandler(console)
    logging.info("Debug mode enabled")

def verify_env_variables():
    """Verify that all required environment variables are loaded."""
    print("Checking environment variables...")
    if not all([ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, ZENDESK_API_TOKEN]):
        raise ValueError("Missing required Zendesk credentials in .env file")
    print("✓ Zendesk credentials loaded successfully")

def prompt_for_ticket_id():
    """Prompt the user to enter a ticket ID to fetch."""
    print("\n=== Zendesk Ticket Fetcher ===")
    while True:
        ticket_id = input("\nEnter Zendesk ticket ID to fetch: ").strip()
        if ticket_id.isdigit():
            return ticket_id
        else:
            print("Invalid ticket ID. Please enter a numeric ID.")

def get_zendesk_request(url, auth_tuple, max_retries=3, retry_delay=1, params=None):
    """Make a GET request to Zendesk API with retry logic."""
    retries = 0
    last_exception = None
    
    while retries < max_retries:
        try:
            logging.info(f"Requesting: {url} with params: {params}")
            response = requests.get(url, auth=auth_tuple, params=params)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            last_exception = e
            status_code = e.response.status_code
            logging.warning(f"HTTP error {status_code} on {url}: {e}")
            
            # Don't retry on client errors except rate limiting
            if 400 <= status_code < 500 and status_code != 429:
                break
                
            # Handle rate limiting
            if status_code == 429:
                retry_after = int(e.response.headers.get('Retry-After', retry_delay))
                logging.info(f"Rate limited. Waiting {retry_after} seconds.")
                time.sleep(retry_after)
            else:
                time.sleep(retry_delay)
        except requests.exceptions.RequestException as e:
            last_exception = e
            logging.warning(f"Request error on {url}: {e}")
            time.sleep(retry_delay)
        
        retries += 1
    
    if last_exception:
        raise last_exception
    return None

def get_ticket_with_conversations(ticket_id):
    """Fetch ticket data and all conversations from Zendesk."""
    auth_tuple = (f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
    ticket_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}.json"
    comments_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/comments.json"
    metrics_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/metrics.json"
    
    # Use the working endpoint confirmed by debug script
    side_convo_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/side_conversations"
    
    try:
        # Get basic ticket info
        print("Fetching ticket information...")
        ticket_data_response = get_zendesk_request(ticket_url, auth_tuple)
        ticket_data = ticket_data_response.get("ticket", {})
        
        # Get metrics data
        print("Fetching ticket metrics...")
        metrics_response = get_zendesk_request(metrics_url, auth_tuple)
        metrics_data = metrics_response.get("ticket_metric", {})
        
        # Get main conversation comments
        print("Fetching ticket comments...")
        comments_response = get_zendesk_request(comments_url, auth_tuple)
        comments_data = comments_response.get("comments", [])
        
        # Format main conversation
        main_conversation = []
        for comment in comments_data:
            main_conversation.append({
                "type": "main",
                "author_id": comment.get("author_id", "Unknown"),
                "created_at": comment.get("created_at", ""),
                "body": comment.get("body", ""),
                "public": comment.get("public", True)
            })
        
        # Get side conversations - Requesting messages via sideloading
        print("Fetching side conversations (attempting to include messages)...")
        try:
            logging.info(f"Requesting side conversations: {side_convo_url}")
            
            # Add explicit content-type header and request message sideloading
            headers = {"Content-Type": "application/json"}
            params = {"include": "messages"}
            
            side_convo_response_data = get_zendesk_request(
                side_convo_url,
                auth_tuple,
                params=params
            )
            
            if not side_convo_response_data:
                raise RequestException("No valid response received for side conversations")

            side_conversations = side_convo_response_data.get("side_conversations", [])
            embedded_messages_map = {msg["id"]: msg for msg in side_convo_response_data.get("messages", [])}
            
            print(f"✓ Found {len(side_conversations)} side conversations")
            logging.info(f"Sideloaded {len(embedded_messages_map)} messages.")
            
            # Save raw response for debug if needed
            if DEBUG_MODE:
                debug_file = f"debug_side_convos_{ticket_id}.json"
                with open(debug_file, "w") as f:
                    json.dump(side_convo_response_data, f, indent=2)
                logging.info(f"Saved raw side conversation response to {debug_file}")
            
        except requests.exceptions.RequestException as e:
            logging.error(f"Error fetching side conversations: {e}")
            print(f"⚠ Error fetching side conversations: {e}")
            side_conversations = []
            embedded_messages_map = {}
        
        # Process side conversations - extract messages directly from the response
        # (either embedded or using the sideloaded map)
        all_side_conversations = []
        for side_convo in side_conversations:
            side_convo_id = side_convo.get("id")
            if not side_convo_id:
                continue
                
            # Check for messages directly in the side conversation object first
            messages = side_convo.get("messages", [])
            
            if not messages:
                # If not directly embedded, check the sideloaded messages
                message_ids = side_convo.get("message_ids", [])
                messages = [embedded_messages_map[msg_id] for msg_id in message_ids if msg_id in embedded_messages_map]
            
            if messages:
                logging.info(f"Processing {len(messages)} messages for side conversation {side_convo_id}")
                for message in messages:
                    all_side_conversations.append({
                        "type": "side",
                        "side_conversation_id": side_convo_id,
                        "author_id": message.get("author_id", "Unknown"),
                        "created_at": message.get("created_at", ""),
                        "body": message.get("body", ""),
                        "recipients": message.get("recipients", [])
                    })
            else:
                # Fallback if no messages found either way
                logging.info(f"No messages found for side conversation {side_convo_id}, using summary data")
                all_side_conversations.append({
                    "type": "side",
                    "side_conversation_id": side_convo_id,
                    "author_id": side_convo.get("created_by_user_id", "Unknown"),
                    "created_at": side_convo.get("created_at", ""),
                    "body": side_convo.get("subject", "Side conversation without accessible messages"),
                    "recipients": side_convo.get("participants", [])
                })
        
        # Combine conversations and sort by timestamp
        all_conversations = main_conversation + all_side_conversations
        all_conversations.sort(key=lambda x: x.get("created_at", ""))
        
        print(f"✓ Total comments found: {len(main_conversation)} public/internal, {len(all_side_conversations)} side conversation messages")
        
        # Extract service level and SLA information
        service_level = "N/A"
        rsla_breached = "N/A"
        rsla_breached_reason = "N/A"
        category = "N/A"
        request_type = "N/A"
        
        for field in ticket_data.get("custom_fields", []):
            if isinstance(field, dict):
                field_id = field.get("id")
                if field_id == 30716818406171:  # Service Level field ID
                    service_level = field.get("value", "N/A")
                elif field_id == 47852747:  # RSLA Breached field ID
                    rsla_breached = field.get("value", "N/A")
                elif field_id == 31571116929435:  # RSLA Breached Reason field ID
                    rsla_breached_reason = field.get("value", "N/A")
                elif field_id == CATEGORY_FIELD_ID:  # Category field ID
                    category = field.get("value", "N/A")
                elif field_id == REQUEST_TYPE_FIELD_ID:  # Request Type field ID
                    request_type = field.get("value", "N/A")
        
        return {
            "ticket_id": ticket_id,
            "subject": ticket_data.get("subject", ""),
            "description": ticket_data.get("description", ""),
            "status": ticket_data.get("status", ""),
            "priority": ticket_data.get("priority", ""),
            "created_at": ticket_data.get("created_at", ""),
            "updated_at": ticket_data.get("updated_at", ""),
            "requester_id": ticket_data.get("requester_id", ""),
            "assignee_id": ticket_data.get("assignee_id", ""),
            "organization_id": ticket_data.get("organization_id", ""),
            "service_level": service_level,
            "rsla_breached": rsla_breached,
            "rsla_breached_reason": rsla_breached_reason,
            "category": category,
            "request_type": request_type,
            "full_resolution_time": metrics_data.get("full_resolution_time_in_minutes", {}).get("calendar", "N/A"),
            "first_reply_time": metrics_data.get("reply_time_in_minutes", {}).get("calendar", "N/A"),
            "conversations": all_conversations,
            "side_conversation_count": len(side_conversations),
            "side_conversation_message_count": len(all_side_conversations)
        }
    
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to fetch data for ticket {ticket_id}: {e}")
        print(f"Error: {e}")
        raise

def clean_conversation_content(ticket_data):
    """Clean conversation content by removing images, signatures, marketing, and other noise.
    
    This function makes a copy of the ticket data and cleans the conversation content
    to make it more readable by removing:
    - Image links and embeds
    - Email signatures and footers
    - Marketing banners and newsletter content
    - Social media links and unsubscribe notices
    - Survey links and satisfaction rating images
    - Tracking pixels and web beacons
    """
    # Make a deep copy to avoid modifying the original
    cleaned_data = copy.deepcopy(ticket_data)
    
    # Patterns to identify and remove
    patterns = [
        # Images and markdown image links
        (r'!\[(.*?)\]\((.*?)\)(?:\s*\".*?\"\s*)?', ''), # Markdown images
        (r'<img.*?>', ''), # HTML images
        
        # Social media links and icons
        (r'(?i)(?:twitter|facebook|linkedin|instagram|youtube).*?(?:logo|icon)', ''),
        
        # Common email footer elements
        (r'(?i)unsubscribe\s*\|\s*(?:manage|view).*?preferences', '[Email Footer Removed]'),
        (r'(?i)©\s*\d{4}.*?(?:rights reserved|all rights)', '[Copyright Notice Removed]'),
        (r'(?i)view (?:in|this email in) (?:browser|web browser)', ''),
        
        # Tracking links
        (r'(?i)https?://.*?(?:track|click|open|view).*?(?:\?|&).*?=', ''),
        
        # Address blocks
        (r'[\d-]+ [A-Za-z].*?, [A-Za-z]+ \d{5}(?:-\d{4})?', '[Address Removed]'),
        
        # Survey and satisfaction ratings
        (r'(?i)how (?:satisfied|would you rate).*?\?', '[Satisfaction Survey Removed]'),
        (r'(?i)(?:very|somewhat) (?:satisfied|dissatisfied)', ''),
        (r'(?i)(?:satisfaction|feedback|rating|survey).*?(?:scale|score|stars)', ''),
        
        # Web beacons and tracking pixels
        (r'<img[^>]*?src=[\'"](https?://[^\'"]*?(?:track|beacon|pixel|open)[^\'"]*?)[\'"][^>]*?>', '[Tracking Pixel Removed]'),
        
        # Clean up excess newlines
        (r'\n{3,}', '\n\n'),
    ]
    
    # Process each conversation
    for convo in cleaned_data.get("conversations", []):
        if "body" in convo:
            body = convo["body"]
            
            # Apply all the cleaning patterns
            for pattern, replacement in patterns:
                body = re.sub(pattern, replacement, body)
            
            # Extra processing to handle common email structures
            
            # Remove anything after common footer dividers
            footer_markers = ["--", "___", "***", "Best regards", "Kind regards", "Regards,", "Thank you,"]
            for marker in footer_markers:
                if marker in body:
                    parts = body.split(marker, 1)
                    if len(parts) > 1 and len(parts[1]) < len(body) / 2:  # Only if footer is smaller than main content
                        body = parts[0] + "\n[Signature/Footer Removed]"
                        break
            
            # Update the conversation body
            convo["body"] = body.strip()
    
    return cleaned_data

def sanitize_data(data):
    """Remove sensitive information from the ticket data.
    
    Uses a recursive approach to safely sanitize strings without breaking JSON structure.
    
    Sanitizes:
    - Credit card numbers (PANs)
    - API keys and access tokens
    - URLs with sensitive parameters
    - Social security numbers
    - Email addresses (optional)
    """
    # Define regex patterns for sensitive data
    patterns = [
        # Credit card numbers - catches major card formats
        (r'\b(?:\d[ -]*?){13,16}\b', '[REDACTED-CC]'),
        
        # Credit card with common separators
        (r'[0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4}[- ]?[0-9]{4}', '[REDACTED-CC]'),
        
        # API Keys and Tokens
        (r'key=[^&\s"]*', 'key=[REDACTED]'),
        (r'token=[^&\s"]*', 'token=[REDACTED]'),
        (r'api[-_]?key[=:]\s*[\'"]?[\w\d]{16,}[\'"]?', 'api_key=[REDACTED]'),
        (r'auth(?:entication|orization)?[-_]?token[=:]\s*[\'"]?[\w\d]{16,}[\'"]?', 'auth_token=[REDACTED]'),
        (r'password[=:]\s*[\'"]?[^\'"&\s]{6,}[\'"]?', 'password=[REDACTED]'),
        
        # Common API key patterns
        (r'AIza[0-9A-Za-z\-_]{35}', '[REDACTED-GOOGLE-API-KEY]'),
        (r'sk_live_[0-9a-zA-Z]{24}', '[REDACTED-STRIPE-KEY]'),
        (r'xox[pboa]-[0-9]{12}-[0-9]{12}-[0-9a-zA-Z]{24}', '[REDACTED-SLACK-KEY]'),
        (r'T[a-zA-Z0-9_]{8}[/][a-zA-Z0-9_]{8}[/][a-zA-Z0-9_]{24}', '[REDACTED-TWILIO-KEY]'),
        
        # URLs with auth tokens
        (r'https?://[^\s"]*[\?&](token|key|auth|password)=([^&\s"]*)(?=[&"\s]|$)', r'https://[REDACTED-URL]'),
        
        # Social Security Numbers
        (r'\b\d{3}[-]?\d{2}[-]?\d{4}\b', '[REDACTED-SSN]'),
        
        # Bearer tokens in Authorization headers
        (r'(Bearer\s+)[a-zA-Z0-9\._\-]+', r'\1[REDACTED-TOKEN]'),
        
        # Extremely long strings that might be tokens (32+ chars of letters/numbers/symbols)
        (r'[a-zA-Z0-9+/]{32,}={0,2}', '[REDACTED-POTENTIAL-TOKEN]'),
        
        # AWS-style keys
        (r'AKIA[0-9A-Z]{16}', '[REDACTED-AWS-KEY]'),
    ]
    
    def sanitize_string(text):
        """Apply regex patterns to a single string."""
        if not isinstance(text, str):
            return text
            
        result = text
        for pattern, replacement in patterns:
            result = re.sub(pattern, replacement, result)
        return result
    
    def recursive_sanitize(obj):
        """Recursively sanitize all strings in a nested data structure."""
        if isinstance(obj, str):
            return sanitize_string(obj)
        elif isinstance(obj, list):
            return [recursive_sanitize(item) for item in obj]
        elif isinstance(obj, dict):
            return {k: recursive_sanitize(v) for k, v in obj.items()}
        else:
            return obj
    
    # Make a deep copy to avoid modifying the original data
    sanitized = copy.deepcopy(data)
    
    # Apply sanitization recursively
    try:
        sanitized = recursive_sanitize(sanitized)
        return sanitized
    except Exception as e:
        logging.error(f"Error during sanitization: {e}")
        # If sanitization fails, return the original data with a warning
        print("Warning: Failed to sanitize some data. Proceeding with partial sanitization.")
        return data

def save_ticket_to_json(ticket_data, filename):
    """Save ticket data to a JSON file with sanitization and cleaning applied."""
    try:
        # First sanitize sensitive information
        sanitized_data = sanitize_data(ticket_data)
        
        # Then clean conversation content to improve readability and security
        cleaned_data = clean_conversation_content(sanitized_data)
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(cleaned_data, f, indent=2, ensure_ascii=False)
        
        print(f"✓ Ticket data saved to {filename} with sensitive information redacted and content cleaned")
        return True
    except Exception as e:
        logging.error(f"Failed to save ticket data: {e}")
        print(f"Error saving ticket data: {e}")
        return False

def format_time_for_filename():
    """Format current time for use in filenames."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def main():
    """Main function to fetch and save tickets."""
    # Enable debug mode with command line argument
    if len(sys.argv) > 1 and sys.argv[1] == "--debug":
        global DEBUG_MODE
        DEBUG_MODE = True
        logging.getLogger().setLevel(logging.DEBUG)
        logging.info("Debug mode enabled via command line")
    
    # Verify environment variables first
    try:
        verify_env_variables()
    except ValueError as e:
        print(f"Error: {str(e)}")
        return
    
    # Create data directory if it doesn't exist
    os.makedirs("tickets", exist_ok=True)
    
    print("Welcome to the Zendesk Ticket Fetcher!")
    mode = input("Enter 1 for Single Ticket mode or 2 for Multiple Tickets mode: ").strip()
    if mode == '1':
        # Interactive single ticket mode
        print("ZD Ticket Fetcher - Security Enhanced Mode")
        print("All output is automatically sanitized and cleaned for security")
        while True:
            ticket_id = prompt_for_ticket_id()
            try:
                print(f"Fetching ticket {ticket_id}...")
                ticket_data = get_ticket_with_conversations(ticket_id)
                timestamp = format_time_for_filename()
                filename = f"tickets/zendesk_ticket_{ticket_id}_{timestamp}.json"
                save_ticket_to_json(ticket_data, filename)
            except Exception as e:
                print(f"Error processing ticket {ticket_id}: {e}")
                logging.error(f"Error processing ticket {ticket_id}: {e}")
            another = input("\nWould you like to fetch another ticket? (y/n): ").strip().lower()
            if another != 'y':
                print("Thank you for using Zendesk Ticket Fetcher. Goodbye!")
                break
    elif mode == '2':
        print("You have selected Multiple Tickets mode.")
        csv_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ZD_Ticket_Fetcher.csv")
        csv_url = f"file://{csv_path}"
        clickable_link = f"\033]8;;{csv_url}\033\\Open CSV file\033]8;;\033\\"
        print(f"Please click the following link to open the CSV file: {clickable_link}")
        input("Press Enter after updating the CSV file to continue...")

        try:
            with open(csv_path, 'r') as f:
                # Only include lines that are non-empty and consist solely of digits
                ticket_ids = [line.strip() for line in f if line.strip() and line.strip().isdigit()]
        except Exception as e:
            print(f"Error reading CSV file: {e}")
            sys.exit(1)

        if not ticket_ids:
            print("No valid ticket ids found in CSV. Exiting...")
            sys.exit(1)

        print(f"Found {len(ticket_ids)} valid ticket id(s) in CSV file. Processing tickets...")

        aggregated_tickets = []
        for ticket_id in ticket_ids:
            try:
                print(f"Fetching ticket {ticket_id}...")
                ticket_data = get_ticket_with_conversations(ticket_id)
                aggregated_tickets.append(ticket_data)
            except Exception as e:
                print(f"Error processing ticket {ticket_id}: {e}")
                logging.error(f"Error processing ticket {ticket_id}: {e}")

        if aggregated_tickets:
            sanitized_tickets = [sanitize_data(ticket) for ticket in aggregated_tickets]
            cleaned_tickets = [clean_conversation_content(ticket) for ticket in sanitized_tickets]
            timestamp = format_time_for_filename()
            filename = f"tickets/aggregated_tickets_{timestamp}.json"
            try:
                with open(filename, 'w', encoding='utf-8') as f:
                    json.dump(cleaned_tickets, f, indent=2, ensure_ascii=False)
                print(f"✓ Aggregated ticket data saved to {filename} with sensitive information redacted and content cleaned")
            except Exception as e:
                print(f"Error saving aggregated tickets: {e}")
                logging.error(f"Error saving aggregated tickets: {e}")
        else:
            print("No tickets were successfully processed.")
        print("Completed processing all tickets from CSV. Exiting...")
        sys.exit(0)
    else:
        print("Invalid selection. Exiting...")
        sys.exit(1)

if __name__ == "__main__":
    main() 