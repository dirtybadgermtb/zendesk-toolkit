import os
import sys
import csv
import json
import requests
import argparse
import re
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

# Zendesk credentials
ZENDESK_SUBDOMAIN = os.getenv("ZENDESK_SUBDOMAIN")
ZENDESK_EMAIL = os.getenv("ZENDESK_EMAIL")
ZENDESK_API_TOKEN = os.getenv("ZENDESK_API_TOKEN")
TICKET_ID = "86371"  # Hardcoded ticket ID

if not all([ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, ZENDESK_API_TOKEN]):
    raise ValueError("Zendesk credentials missing in .env")

def clean_message(message: str) -> str:
    """
    Clean a message by removing signatures, links, and unnecessary formatting.
    
    Args:
        message: The message text to clean
        
    Returns:
        Cleaned message text
    """
    if not message:
        return ""
        
    # Remove email signatures (typically after "Thanks," or "Regards,")
    signature_patterns = [
        r"Thanks,.*$",
        r"Regards,.*$",
        r"Best regards,.*$",
        r"Cheers,.*$",
        r"Sincerely,.*$",
        r"Best,.*$",
        r"Kind regards,.*$",
        r"Warm regards,.*$",
        r"Respectfully,.*$",
        r"Yours truly,.*$"
    ]
    
    for pattern in signature_patterns:
        message = re.sub(pattern, "", message, flags=re.DOTALL | re.IGNORECASE)
    
    # Remove URLs
    message = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', message)
    
    # Remove markdown images
    message = re.sub(r'!\[.*?\]\(.*?\)', '', message)
    
    # Remove HTML tags
    message = re.sub(r'<[^>]+>', '', message)
    
    # Remove multiple newlines
    message = re.sub(r'\n\s*\n', '\n\n', message)
    
    # Remove leading/trailing whitespace
    message = message.strip()
    
    return message

def get_ticket(ticket_id):
    """Fetch ticket details, main conversation, and side conversations from Zendesk."""
    ticket_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}"
    convo_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/comments?include=users"
    side_convo_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/side_conversations"
    
    try:
        # Get basic ticket info
        ticket_resp = requests.get(f"{ticket_url}.json", 
                                 auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
        ticket_resp.raise_for_status()
        ticket = ticket_resp.json()["ticket"]

        # Get main conversation with all comments
        convo_resp = requests.get(convo_url, 
                                auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
        convo_resp.raise_for_status()
        
        # Extract main conversation
        comments = convo_resp.json()["comments"]
        conversation = []
        
        for comment in comments:
            created = comment.get("created_at", "")
            body = clean_message(comment.get("body", ""))
            conversation.append({
                "type": "main",
                "timestamp": created,
                "message": body
            })

        # Try to get side conversations, but don't fail if they can't be retrieved
        try:
            side_convo_resp = requests.get(side_convo_url,
                                         auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
            side_convo_resp.raise_for_status()
            
            # Extract side conversations
            side_conversations = side_convo_resp.json().get("side_conversations", [])
            for side_convo in side_conversations:
                side_convo_id = side_convo.get("id")
                if side_convo_id:
                    try:
                        # Get events for this side conversation
                        events_url = f"{side_convo_url}/{side_convo_id}/events"
                        events_resp = requests.get(events_url,
                                                auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
                        events_resp.raise_for_status()
                        events = events_resp.json().get("events", [])
                        
                        for event in events:
                            event_data = {
                                "type": "side",
                                "side_conversation_id": side_convo_id,
                                "event_type": event.get("type", ""),
                                "timestamp": event.get("created_at", "")
                            }
                            
                            # Only add message-related fields if there's a message
                            if event.get("message"):
                                event_data.update({
                                    "message": clean_message(event["message"].get("body", ""))
                                })
                            
                            conversation.append(event_data)
                    except requests.exceptions.RequestException as e:
                        print(f"Warning: Could not retrieve events for side conversation {side_convo_id}: {e}")
                        continue
        except requests.exceptions.RequestException as e:
            print(f"Warning: Could not retrieve side conversations for ticket {ticket_id}: {e}")

        # Sort all conversations by timestamp
        conversation.sort(key=lambda x: x["timestamp"])

        return {
            "ticket_id": ticket_id,
            "subject": ticket.get("subject", ""),
            "description": clean_message(ticket.get("description", "")),
            "status": ticket.get("status", ""),
            "priority": ticket.get("priority", ""),
            "created_at": ticket.get("created_at", ""),
            "updated_at": ticket.get("updated_at", ""),
            "conversation": conversation,
            "service_level": ticket.get("service_level", None),
            "rsla_breached": ticket.get("rsla_breached", False),
            "rsla_breached_reason": ticket.get("rsla_breached_reason", None)
        }

    except requests.exceptions.RequestException as e:
        print(f"Error processing ticket {ticket_id}: {e}")
        return None

def get_all_conversations():
    """Fetch both main and side conversations for the ticket."""
    ticket_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{TICKET_ID}"
    comments_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{TICKET_ID}/comments"
    side_convo_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{TICKET_ID}/side_conversations"
    
    try:
        # Get main conversation comments
        print(f"\nFetching main conversation for ticket {TICKET_ID}...\n")
        comments_response = requests.get(
            comments_url,
            auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
        )
        comments_response.raise_for_status()
        
        print("Main Conversation:")
        print("-" * 50)
        for comment in comments_response.json().get("comments", []):
            print(f"From: {comment.get('author_id')}")
            print(f"Time: {comment.get('created_at')}")
            print(f"Message: {comment.get('body')}")
            if comment.get('attachments'):
                print(f"Attachments: {len(comment.get('attachments'))} files")
            print("-" * 50)
        
        # Get side conversations
        print(f"\nFetching side conversations...\n")
        side_convo_response = requests.get(
            side_convo_url,
            auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
        )
        side_convo_response.raise_for_status()
        
        for convo in side_convo_response.json().get("side_conversations", []):
            convo_id = convo.get("id")
            print(f"\nSide Conversation ID: {convo_id}")
            print(f"State: {convo.get('state')}")
            print(f"Subject: {convo.get('subject')}")
            print(f"Channel: {convo.get('channel_type', 'unknown')}")
            print("-" * 50)
            
            if convo_id:
                # Get events for this side conversation
                events_url = f"{side_convo_url}/{convo_id}/events"
                events_response = requests.get(
                    events_url,
                    auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
                )
                events_response.raise_for_status()
                
                for event in events_response.json().get("events", []):
                    print(f"Event Type: {event.get('type')}")
                    print(f"From: {event.get('author_id')}")
                    print(f"Time: {event.get('created_at')}")
                    if event.get('message'):
                        print(f"Message: {event.get('message').get('body')}")
                    if event.get('recipients'):
                        print(f"Recipients: {event.get('recipients')}")
                    print("-" * 50)
                
    except requests.exceptions.RequestException as e:
        print(f"Error: {e}")
        if hasattr(e, 'request'):
            print(f"Failed URL: {e.request.url}")

def read_ticket_ids(csv_path):
    """Read ticket IDs from CSV file."""
    ids = []
    try:
        with open(csv_path, "r", newline="") as f:
            reader = csv.DictReader(f)
            if "ticket_id" not in reader.fieldnames:
                raise ValueError("CSV file must have a 'ticket_id' column")
            for row in reader:
                t_id = row.get("ticket_id", "").strip()
                if t_id:
                    ids.append(t_id)
        return ids
    except Exception as e:
        print(f"CSV read error: {e}")
        return []

def parse_args():
    parser = argparse.ArgumentParser(description="Extract Zendesk ticket data to build a training dataset.")
    parser.add_argument("-c", "--csv", default="tickets.csv", help="CSV file containing ticket IDs")
    parser.add_argument("-o", "--output", default="zendesk_dataset3.json", help="Output JSON filename")
    return parser.parse_args()

def main():
    args = parse_args()
    ticket_ids = read_ticket_ids(args.csv)                  
    if not ticket_ids:
        print("No ticket IDs found in CSV file. Please add ticket IDs to the CSV file.")
        sys.exit(1)

    tickets = []
    for tid in ticket_ids:
        print(f"Processing ticket {tid}...")
        data = get_ticket(tid)
        if data:
            tickets.append(data)
    
    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(tickets, f, indent=4)
    print(f"Dataset extraction complete; output saved to {args.output}")

if __name__ == "__main__":
    # Prompt for ticket ID at runtime
    ticket_id = input("Enter Zendesk ticket ID: ").strip()
    data = get_ticket(ticket_id)
    if not data:
        print(f"❌ Failed to retrieve ticket {ticket_id}")
        sys.exit(1)

    # Save full JSON payload to a file
    output_filename = f"ticket_{ticket_id}_conversations.json"
    with open(output_filename, "w", encoding="utf-8") as out_f:
        json.dump(data, out_f, indent=4)
    print(f"✅ Conversations saved to {output_filename}")
