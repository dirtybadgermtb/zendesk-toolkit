#!/usr/bin/env python3
"""
Super Easy Zendesk Ticket Classifier - No Coding Experience Required!

This script automatically determines which Zendesk tickets to include in your reporting.
Just double-click the script to run it (or use the Terminal instructions below).

HOW TO USE:
-----------
1. SIMPLEST: Double-click this script to run with default settings
   - It will read from included_tickets.csv in the same folder
   - Results will be saved to classified_tickets.csv

2. COMMAND LINE OPTION: Run from Terminal with custom files
   python3 ticket_classifier.py [input_file.csv] [output_file.csv]

3. EXAMPLE:
   python3 ticket_classifier.py my_tickets.csv my_results.csv

WHAT THIS DOES:
--------------
- Reads your Zendesk ticket data
- Applies rules to decide which tickets to include/exclude
- Saves results with a new "Auto Include" column
- Creates a summary of how many tickets were included/excluded
"""

import csv
import re
import sys
import os
from collections import defaultdict


def classify_ticket(ticket):
    """
    Classify a ticket as 'Include' or 'Remove' based on business rules.
    
    Args:
        ticket: Dictionary containing ticket data
    
    Returns:
        'Include' or 'Remove'
    """
    # Convert emails to lowercase for comparison
    submitter_email = str(ticket.get('Submitter email', '')).lower()
    requester_email = str(ticket.get('Requester email', '')).lower()
    
    # Check if First reply time is blank
    has_reply_time = bool(ticket.get('First reply time (min)'))
    
    # Rule 1: Always include tickets with First reply time (not blank)
    if has_reply_time:
        return 'Include'
    
    # Rule 2: Remove tickets where both requester and submitter contain spreedly.com AND first reply time is blank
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
    
    is_automated = any(re.search(pattern, submitter_email, re.IGNORECASE) for pattern in automated_patterns)
    is_notification_subject = any(re.search(pattern, str(ticket.get('Ticket subject', '')), re.IGNORECASE) for pattern in notification_subjects)
    
    if (is_automated or is_notification_subject) and not has_reply_time:
        return 'Remove'
    
    # Rule 4: Remove tickets with random character subjects (likely spam)
    subject = str(ticket.get('Ticket subject', ''))
    spam_pattern = r'[a-zA-Z]{1,3}[a-zA-Z0-9_]{2,4}__IP_.+__[0-9OA-Za-z]+\+qun\d+'
    if re.search(spam_pattern, subject):
        return 'Remove'
    
    # Rule 5: Check for specific categories that indicate removal
    removal_categories = [
        'Autoresponder/Spam',
        'Notifications: Gateway/Partner'
    ]
    
    category = str(ticket.get('Category', ''))
    if category in removal_categories and not has_reply_time:
        return 'Remove'
    
    # Rule 6: Include tickets where requester != submitter (customer interaction)
    if submitter_email != requester_email:
        return 'Include'
    
    # Rule 7: Include all tickets with company organizations (not Individual User)
    organization = str(ticket.get('Ticket organization name', ''))
    if organization and organization != 'Individual User':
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
    channel = str(ticket.get('Ticket channel', ''))
    customer_comm = (
        channel in ['Web', 'Email', 'Messaging'] and
        not re.search(r'Maintenance|Alert|ABU Registration|Account Updater', subject)
    )
    
    if customer_comm:
        return 'Include'
    else:
        return 'Remove'


def process_tickets(input_file, output_file):
    """
    Process CSV file with ticket data and classify each ticket.
    
    Args:
        input_file: Path to input CSV file
        output_file: Path to output CSV file
    
    Returns:
        Tuple of (success, message)
    """
    print(f"🔍 Looking for ticket data in '{input_file}'")
    
    # Make sure the input file exists
    if not os.path.exists(input_file):
        return False, f"❌ ERROR: The file '{input_file}' doesn't exist in this folder."
    
    # Try different encodings to handle potential encoding issues
    encodings = ['utf-8', 'latin-1', 'cp1252']
    
    tickets = []
    success = False
    
    for encoding in encodings:
        try:
            with open(input_file, 'r', encoding=encoding) as f:
                reader = csv.DictReader(f)
                tickets = list(reader)
            success = True
            print(f"✅ Successfully loaded file (using {encoding} encoding)")
            break
        except UnicodeDecodeError:
            print(f"   (Trying different file encoding...)")
            continue
    
    if not success:
        # Last resort - use replace error handler
        try:
            import codecs
            with codecs.open(input_file, 'r', encoding='utf-8', errors='replace') as f:
                reader = csv.DictReader(f)
                tickets = list(reader)
            success = True
            print(f"✅ Loaded file (with character replacements)")
        except Exception as e:
            return False, f"❌ ERROR loading file: {e}"
    
    if not tickets:
        return False, f"❌ ERROR: No ticket data found in '{input_file}'"
    
    # Classify tickets
    print(f"🎯 Classifying {len(tickets)} tickets as Include or Remove...")
    for ticket in tickets:
        ticket['Auto Include'] = classify_ticket(ticket)
    
    # Calculate stats
    stats = defaultdict(int)
    for ticket in tickets:
        stats['total'] += 1
        if ticket['Auto Include'] == 'Include':
            stats['include'] += 1
        else:
            stats['remove'] += 1
    
    # Check if manual classifications exist and calculate accuracy
    if 'Created: Include vs Remove' in tickets[0]:
        correct = sum(1 for t in tickets if t.get('Created: Include vs Remove') == t.get('Auto Include'))
        stats['accuracy'] = correct / stats['total'] if stats['total'] > 0 else 0
        print(f"📊 Classification accuracy: {stats['accuracy']:.1%}")
    
    # Save results
    print(f"💾 Saving results to '{output_file}'...")
    try:
        with open(output_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=tickets[0].keys())
            writer.writeheader()
            writer.writerows(tickets)
    except Exception as e:
        return False, f"❌ ERROR writing output file: {e}"
    
    return True, f"🎉 SUCCESS! Processed {stats['total']} tickets: {stats['include']} included, {stats['remove']} removed. Results saved to '{output_file}'"


def handle_special_case():
    """Handle the case where script is double-clicked/run without arguments."""
    # Default filenames
    default_input = "included_tickets.csv"
    default_output = "classified_tickets.csv"
    
    # Show welcome banner
    print("\n" + "="*70)
    print("🎫  ZENDESK TICKET CLASSIFIER  🎫")
    print("="*70)
    
    # Check if default input exists
    if not os.path.exists(default_input):
        print(f"\n❌ ERROR: Could not find '{default_input}' in this folder.")
        print("\nThe script needs your ticket data CSV file to work.")
        print(f"Please make sure '{default_input}' is in the same folder as this script.")
        print("\nOr you can run from terminal with a custom filename:")
        print(f"python3 {os.path.basename(__file__)} your_tickets.csv results.csv")
        input("\nPress Enter to exit...")
        return 1
    
    # Process with default files
    print(f"\nRunning with default settings:")
    print(f"- Input file: {default_input}")
    print(f"- Output file: {default_output}")
    
    success, message = process_tickets(default_input, default_output)
    
    if success:
        print(f"\n{message}")
        print("\n✅ All done! You can now open the results file:")
        print(f"   {os.path.abspath(default_output)}")
    else:
        print(f"\n{message}")
        print("\nPlease check your file and try again.")
    
    # Pause to keep window open
    input("\nPress Enter to exit...")
    return 0 if success else 1


def main():
    """Main function for command-line usage."""
    # If no arguments, assume double-click/simple run
    if len(sys.argv) == 1:
        return handle_special_case()
    
    # If arguments provided but not enough
    if len(sys.argv) < 3:
        print("\n❌ ERROR: Not enough arguments provided.")
        print(f"\nUsage: python3 {os.path.basename(__file__)} <input_csv> <output_csv>")
        print(f"Example: python3 {os.path.basename(__file__)} tickets.csv results.csv")
        print("\nOr simply double-click the script to use default filenames.")
        return 1
    
    # Normal command-line usage
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    
    success, message = process_tickets(input_file, output_file)
    
    if success:
        print(f"\n{message}")
    else:
        print(f"\n{message}")
        print("Please check your file and try again.")
    
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())