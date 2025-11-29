#!/usr/bin/env python3
import requests
from requests.exceptions import RequestException, HTTPError
import json
import os
import re
import csv
import sys
import logging
from dotenv import load_dotenv
from datetime import datetime
import statistics

# Load environment variables from .env
load_dotenv()

# Configuration
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-pro")
ZENDESK_SUBDOMAIN = os.getenv("ZENDESK_SUBDOMAIN")
ZENDESK_EMAIL = os.getenv("ZENDESK_EMAIL")
ZENDESK_API_TOKEN = os.getenv("ZENDESK_API_TOKEN")

# Ensure logs directory exists
os.makedirs("logs", exist_ok=True)

# Configure logging
logging.basicConfig(filename='logs/qa_tool.log', level=logging.ERROR,
                    format='%(asctime)s - %(levelname)s - %(message)s')

def load_rubric(csv_path):
    """Load the QA rubric from CSV file.
    Rows with a missing 'Category' inherit the previous non-empty category.
    """
    rubric = []
    last_category = None
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Skip header rows that contain titles instead of data
                if row.get('Category') and 'Spreedly Support Ad Hoc' in row.get('Category'):
                    continue
                # If Category is blank, use the previous one
                category = row.get('Category').strip() if row.get('Category') else last_category
                if not category or not row.get('Question'):
                    continue
                last_category = category  # update last seen category
                
                weighting = 0
                if row.get('Weighting'):
                    weighting = float(row['Weighting'].strip('%')) / 100

                points = 0
                if row.get('Points'):
                    points = float(row['Points'].strip('%')) / 100

                rubric.append({
                    'category': category,
                    'weighting': weighting,
                    'question': row['Question'],
                    'points': points,
                    'definition': row.get('Definition', '')
                })
        return rubric
    except Exception as e:
        logging.error(f"Error loading rubric: {e}")
        raise

def build_qualitative_prompt(rubric_data):
    """Build a qualitative QA prompt for Gemini that instructs the output markdown format.
    
    The output should have a "Qualitative" header. Under this header, for each Category (with its weight),
    there should be a subheader and a numbered list. Each list item must contain:
      - The full question text (with its percentage weight, if provided)
      - A short answer explaining why.
    """
    prompt = """# Qualitative Analysis

Please evaluate the support ticket using the following rubric. For each rubric category, produce a subheader with the category name and its weighting. Under each category, list each question (completely spelled out) as a numbered item with a short one-sentence explanation of why the answer is Yes/No/Partial based on the ticket details.

Your answer for each question MUST begin with EXACTLY one of these three words: "Yes", "No", or "Partial" followed by the explanation.

Do not include any scoring, calculations, or percentages in your response. Use the following example as your output format:

## Qualitative

### Process (10%)

1. **Question:** Were the correct steps taken to complete this process/task?  
   **Answer:** Yes - The agent followed the proper procedure by doing X, Y, and Z.

### Accuracy (30%)

1. **Question:** Did the associate correctly understand the submitted questions/concerns?  
   **Answer:** No - The response missed key details such as A and B.
2. **Question:** Did the associate correctly resolve all the submitted questions/concerns?  
   **Answer:** Partial - The issue was partially resolved but some aspects remained unaddressed.
3. **Question:** Did the associate establish clear/correct expectations for the customer?  
   **Answer:** Yes - The expectations were clearly set.

Now, please analyze the ticket accordingly using the rubric below.

## Rubric Items
"""
    # Group rubric items by category
    grouped = {}
    for item in rubric_data:
        cat = item['category']
        if cat not in grouped:
            grouped[cat] = {
                'weighting': item['weighting'] * 100,  # convert to percentage
                'items': []
            }
        grouped[cat]['items'].append(item)

    # Append grouped items to prompt
    for category, data in grouped.items():
        prompt += f"\nCategory: {category} ({data['weighting']}%)\n"
        for item in data['items']:
            # Include the question and its internal points percentage
            prompt += f"Question: {item['question']} - {item['definition']}\n"
    
    return prompt

def verify_env_variables():
    """Verify that all required environment variables are loaded."""
    print("Checking environment variables...")
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not found in .env file")
    print("✓ Gemini API key loaded successfully")
    if not all([ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, ZENDESK_API_TOKEN]):
        raise ValueError("Missing required Zendesk credentials in .env file")
    print("✓ Zendesk credentials loaded successfully")

def load_ticket_ids_from_csv(csv_path):
    """Load ticket IDs from a CSV file.
    
    Args:
        csv_path: Path to the CSV file with ticket IDs
        
    Returns:
        List of ticket IDs
    """
    ticket_ids = []
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if 'ticket_id' in row and row['ticket_id'].strip().isdigit():
                    ticket_ids.append(row['ticket_id'].strip())
        
        if not ticket_ids:
            print(f"Warning: No valid ticket IDs found in {csv_path}")
        else:
            print(f"✓ Successfully loaded {len(ticket_ids)} ticket IDs from CSV")
            
        return ticket_ids
    except Exception as e:
        logging.error(f"Error loading ticket IDs from CSV: {e}")
        print(f"Error loading ticket IDs from CSV: {e}")
        return []

def get_ticket_with_conversations(ticket_id):
    """Fetch ticket data and all conversations from Zendesk."""
    ticket_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}.json"
    comments_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/comments.json"
    metrics_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/metrics.json"
    side_convo_url = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}/side_conversations"
    
    try:
        # Get basic ticket info
        ticket_response = requests.get(
            ticket_url,
            auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
        )
        ticket_response.raise_for_status()
        ticket_data = ticket_response.json().get("ticket", {})
        
        # Get metrics data
        metrics_response = requests.get(
            metrics_url,
            auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
        )
        metrics_response.raise_for_status()
        metrics_data = metrics_response.json().get("ticket_metric", {})
        
        # Get main conversation comments
        comments_response = requests.get(
            comments_url,
            auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
        )
        comments_response.raise_for_status()
        comments_data = comments_response.json().get("comments", [])
        
        # Get side conversations
        side_convo_response = requests.get(
            side_convo_url,
            auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
        )
        side_convo_response.raise_for_status()
        side_conversations = side_convo_response.json().get("side_conversations", [])
        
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
        
        # Format side conversations
        all_side_conversations = []
        for side_convo in side_conversations:
            side_convo_id = side_convo.get("id")
            if side_convo_id:
                # Get messages for this side conversation
                messages_url = f"{side_convo_url}/{side_convo_id}/messages"
                try:
                    messages_response = requests.get(
                        messages_url,
                        auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
                    )
                    messages_response.raise_for_status()
                    messages = messages_response.json().get("messages", [])
                except requests.exceptions.HTTPError as e:
                    logging.error(f"Error fetching side conversation messages: {e}")
                    messages = []
                
                for message in messages:
                    all_side_conversations.append({
                        "type": "side",
                        "side_conversation_id": side_convo_id,
                        "author_id": message.get("author_id", "Unknown"),
                        "created_at": message.get("created_at", ""),
                        "body": message.get("body", ""),
                        "recipients": message.get("recipients", [])
                    })
        
        # Combine conversations and sort by timestamp
        all_conversations = main_conversation + all_side_conversations
        all_conversations.sort(key=lambda x: x.get("created_at", ""))
        
        # Extract service level and SLA information
        service_level = "N/A"
        rsla_breached = "N/A"
        rsla_breached_reason = "N/A"
        
        for field in ticket_data.get("custom_fields", []):
            if isinstance(field, dict):
                field_id = field.get("id")
                if field_id == 30716818406171:  # Service Level field ID
                    service_level = field.get("value", "N/A")
                elif field_id == 47852747:  # RSLA Breached field ID
                    rsla_breached = field.get("value", "N/A")
                elif field_id == 31571116929435:  # RSLA Breached Reason field ID
                    rsla_breached_reason = field.get("value", "N/A")
        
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
            "full_resolution_time": metrics_data.get("full_resolution_time_in_minutes", {}).get("calendar", "N/A"),
            "first_reply_time": metrics_data.get("reply_time_in_minutes", {}).get("calendar", "N/A"),
            "conversations": all_conversations
        }
    
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to fetch data for ticket {ticket_id}: {e}")
        raise

def format_time(minutes):
    """Convert minutes to days, hours, and minutes format."""
    if minutes == "N/A":
        return "N/A"

    try:
        minutes = int(minutes)
        days = minutes // (24 * 60)
        remaining_minutes = minutes % (24 * 60)
        hours = remaining_minutes // 60
        mins = remaining_minutes % 60

        parts = []
        if days > 0:
            parts.append(f"{days}d")
        if hours > 0:
            parts.append(f"{hours}h")
        if mins > 0 or not parts:
            parts.append(f"{mins}m")

        return " ".join(parts)
    except (ValueError, TypeError):
        return "N/A"

def format_conversation(conversations, include_internal=True):
    """Format conversations for AI analysis."""
    formatted_text = ""
    
    for convo in conversations:
        convo_type = convo.get("type", "unknown")
        author_id = convo.get("author_id", "Unknown")
        created_at = convo.get("created_at", "")
        body = convo.get("body", "")
        is_public = convo.get("public", True)
        
        # Skip internal notes if not including them
        if convo_type == "main" and not is_public and not include_internal:
            continue
            
        # Format timestamp
        try:
            dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
            time_str = dt.strftime("%Y-%m-%d %H:%M:%S UTC")
        except (ValueError, TypeError):
            time_str = created_at
            
        # Add conversation block
        if convo_type == "main":
            note_type = "Public" if is_public else "Internal Note"
            formatted_text += f"--- {note_type} from Agent {author_id} at {time_str} ---\n{body}\n\n"
        elif convo_type == "side":
            side_id = convo.get("side_conversation_id", "Unknown")
            recipients = ", ".join([r.get("email", "Unknown") for r in convo.get("recipients", [])])
            formatted_text += f"--- Side Conversation {side_id} from Agent {author_id} to {recipients} at {time_str} ---\n{body}\n\n"
            
    return formatted_text

def sanitize_response(text):
    """Remove any potential sensitive information from response."""
    if not text:
        return text

    # List of patterns to sanitize
    patterns = [
        (r'key=[^&\s]*', 'key=[REDACTED]'),
        (r'token=[^&\s]*', 'token=[REDACTED]'),
        (r'AIzaSy[a-zA-Z0-9_-]{33}', '[REDACTED-API-KEY]'),
        (r'https?://[^\s]*key=[^\s&]*', '[REDACTED-URL]'),
        (r'key-[a-zA-Z0-9-_]+', '[REDACTED-KEY]'),
        (r'[a-zA-Z0-9_-]{40}', '[REDACTED-TOKEN]'),
    ]

    for pattern, replacement in patterns:
        text = re.sub(pattern, replacement, text)

    return text

def call_gemini_api(prompt_text, model=GEMINI_MODEL):
    """Calls the Gemini API with the given prompt."""
    api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
    
    headers = {
        "Content-Type": "application/json"
    }

    payload = {
        "contents": [{"parts": [{"text": prompt_text}]}],
        "generationConfig": {
            "temperature": 0.2,
            "topP": 0.8,
            "maxOutputTokens": 8192
        }
    }

    try:
        response = requests.post(
            api_url,
            headers=headers,
            json=payload
        )
        response.raise_for_status()
        return response.json()["candidates"][0]["content"]["parts"][0]["text"]

    except requests.exceptions.RequestException as e:
        raise Exception(f"Gemini API request failed: {e}")

def parse_gemini_response(response_text):
    """Parse the Gemini response to extract evaluations and apply scores based on rules.
    
    Scoring rules:
    - Yes = 100%
    - Partial = 50%
    - No = 0%
    """
    scores = {
        "categories": {},
        "total_score": 0,
        "formatted_text": response_text
    }
    
    # Pattern to match category headers with weightings - this pattern is more flexible
    category_pattern = r'###\s+(.*?)\s+\((\d+)%\)'
    
    # Pattern to match questions and answers - more flexible to match different formats
    # This handles both list number formats (1. and 1.) and different spacing
    question_pattern = r'\d+\.?\s+\*\*Question:\*\*\s+(.*?)\s+\*\*Answer:\*\*\s+(Yes|No|Partial)\s+-\s+(.*?)(?:\n|$)'
    
    # Alternative pattern for the format in the existing report
    alt_pattern = r'\d+\.\s+\*\*Question:\*\*\s+(.*?)\s+\*\*Answer:\*\*\s+(Yes|No|Partial)\s+-\s+(.*?)$'
    
    current_category = None
    current_weight = 0
    total_weighted_score = 0
    total_weight = 0
    
    # Print some debug info
    print(f"Parsing response with {len(response_text.split('n'))} lines")
    
    # Process response text line by line
    lines = response_text.split('\n')
    for i, line in enumerate(lines):
        # Check for category
        category_match = re.search(category_pattern, line)
        if category_match:
            current_category = category_match.group(1)
            current_weight = float(category_match.group(2))
            print(f"Found category: {current_category} with weight {current_weight}%")
            scores["categories"][current_category] = {
                "weight": current_weight,
                "questions": [],
                "score": 0
            }
            total_weight += current_weight
            continue
        
        # Check for question and answer using the primary pattern
        question_match = re.search(question_pattern, line, re.IGNORECASE)
        if not question_match:
            # Try the alternative pattern
            question_match = re.search(alt_pattern, line, re.IGNORECASE)
            
        if not question_match and i < len(lines) - 1:
            # Try with next line included (for multi-line matches)
            combined_lines = line + '\n' + lines[i+1]
            question_match = re.search(question_pattern, combined_lines, re.IGNORECASE)
            if not question_match:
                question_match = re.search(alt_pattern, combined_lines, re.IGNORECASE)
        
        if question_match and current_category:
            question = question_match.group(1)
            answer = question_match.group(2)
            explanation = question_match.group(3)
            
            print(f"Found question in {current_category}: {question[:30]}... with answer: {answer}")
            
            # Apply scoring rules based on the answer
            score = 0
            if answer.lower() == "yes":
                score = 100
            elif answer.lower() == "partial":
                score = 50
            # No remains 0
            
            scores["categories"][current_category]["questions"].append({
                "question": question,
                "answer": answer,
                "explanation": explanation,
                "score": score  # Score applied by our rules, not from Gemini
            })
    
    # Calculate scores for each category
    for category, data in scores["categories"].items():
        if not data["questions"]:
            print(f"Warning: No questions found for category {category}")
            continue
        
        # Calculate average score for the category
        total_score = sum(q["score"] for q in data["questions"])
        data["score"] = total_score / len(data["questions"])
        
        # Add to total weighted score
        total_weighted_score += data["score"] * data["weight"]
        
        print(f"Category {category} score: {data['score']:.1f}% from {len(data['questions'])} questions")
    
    # Calculate total score
    if total_weight > 0:
        scores["total_score"] = total_weighted_score / total_weight
    
    print(f"Total score: {scores['total_score']:.1f}%")
    
    return scores

def format_markdown_with_scores(ticket_data, qualitative_scores):
    """Format markdown output with scores for each question, section, and total.
    
    This keeps the original format but adds scoring information.
    """
    # Start with ticket metadata
    markdown = f"""## Quality Evaluation: Ticket #{ticket_data['ticket_id']}

### Ticket Metadata
| Field | Value |
|-------|-------|
| **Ticket ID** | {ticket_data['ticket_id']} |
| **Subject** | {ticket_data['subject']} |
| **Priority** | {ticket_data['priority']} |
| **Status** | {ticket_data['status']} |
| **Service Level** | {ticket_data['service_level']} |
| **RSLA Breached** | {ticket_data['rsla_breached']} |
| **Full Resolution Time** | {format_time(ticket_data['full_resolution_time'])} |
| **First Reply Time** | {format_time(ticket_data['first_reply_time'])} |

## Qualitative

"""
    # Add each category with its score
    for category, data in qualitative_scores["categories"].items():
        markdown += f"### {category} ({data['weight']}%) - Score: {data['score']:.1f}%\n\n"
        
        # Add each question with its score
        for i, q in enumerate(data["questions"], 1):
            markdown += f"{i}. **Question:** {q['question']}  \n"
            markdown += f"   **Answer:** {q['answer']} - {q['explanation']}  \n"
            markdown += f"   **Score:** {q['score']}%\n\n"
    
    # Add total score at the end with emphasis
    markdown += f"### **Total Qualitative Score: {qualitative_scores['total_score']:.1f}%**\n\n"
    
    # Add score breakdown table
    markdown += "### Score Summary\n\n"
    markdown += "| Category | Weight | Score |\n"
    markdown += "|----------|--------|-------|\n"
    
    for category, data in qualitative_scores["categories"].items():
        markdown += f"| {category} | {data['weight']}% | {data['score']:.1f}% |\n"
    
    markdown += f"| **Total** | **100%** | **{qualitative_scores['total_score']:.1f}%** |\n\n"
    
    return markdown

def create_summary(ticket_results):
    """Create a summary of all analyzed tickets.
    
    Args:
        ticket_results: List of dictionaries containing ticket data and scores
        
    Returns:
        String containing markdown formatted summary
    """
    if not ticket_results:
        return "No tickets were successfully analyzed."
    
    # Extract all scores
    all_qualitative_scores = [t['qualitative_scores']['total_score'] for t in ticket_results 
                             if 'qualitative_scores' in t and 'total_score' in t['qualitative_scores']]
    
    # Calculate averages per category across all tickets
    category_averages = {}
    
    # First collect all categories
    for ticket in ticket_results:
        if 'qualitative_scores' not in ticket or 'categories' not in ticket['qualitative_scores']:
            continue
            
        for category, data in ticket['qualitative_scores']['categories'].items():
            if category not in category_averages:
                category_averages[category] = {
                    'scores': [],
                    'weight': data['weight']  # Assuming weight is consistent across tickets
                }
            category_averages[category]['scores'].append(data['score'])
    
    # Then calculate averages
    for category, data in category_averages.items():
        data['average'] = statistics.mean(data['scores']) if data['scores'] else 0
    
    # Calculate the overall average score
    overall_average = statistics.mean(all_qualitative_scores) if all_qualitative_scores else 0
    
    # Create summary markdown
    summary = f"""# QA Analysis Summary

## Overview
- **Number of Tickets Reviewed:** {len(ticket_results)}
- **Average Qualitative Score:** {overall_average:.1f}%

## Category Averages

| Category | Weight | Average Score |
|----------|--------|--------------|
"""
    
    # Add each category's average
    for category, data in category_averages.items():
        summary += f"| {category} | {data['weight']}% | {data['average']:.1f}% |\n"
    
    summary += f"| **Overall** | **100%** | **{overall_average:.1f}%** |\n\n"
    
    # Add table of all tickets with their scores
    summary += "## Individual Ticket Scores\n\n"
    summary += "| Ticket ID | Subject | Qualitative Score |\n"
    summary += "|-----------|---------|-------------------|\n"
    
    for ticket in ticket_results:
        ticket_id = ticket['ticket_data']['ticket_id']
        subject = ticket['ticket_data']['subject']
        qual_score = ticket['qualitative_scores']['total_score'] if 'qualitative_scores' in ticket else "N/A"
        
        summary += f"| {ticket_id} | {subject[:40]}{'...' if len(subject) > 40 else ''} | {qual_score:.1f}% |\n"
    
    return summary

def main():
    """Main function to process multiple tickets from CSV."""
    # Verify environment variables first
    try:
        verify_env_variables()
    except ValueError as e:
        print(f"Error: {sanitize_response(str(e))}")
        sys.exit(1)
    
    # Load the rubric with an absolute path
    try:
        rubric_path = os.path.join(os.path.dirname(__file__), 'Multiple_QA_Q2.2025.csv')
        rubric_data = load_rubric(rubric_path)
        print("✓ Rubric loaded successfully")
    except Exception as e:
        print(f"Error loading rubric: {e}")
        sys.exit(1)
    
    # Load ticket IDs from CSV
    csv_path = os.path.join(os.path.dirname(__file__), 'Multiple_QA_Q2.2025.csv')
    ticket_ids = load_ticket_ids_from_csv(csv_path)
    
    if not ticket_ids:
        print("No valid ticket IDs found. Please check the CSV file.")
        sys.exit(1)
    
    print(f"Preparing to analyze {len(ticket_ids)} tickets...")
    
    # Create timestamp for filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = f"reports/Multiple_QA_Q2.2025_Multi_{timestamp}.md"
    
    # Create reports directory if it doesn't exist
    os.makedirs("reports", exist_ok=True)
    
    # Process each ticket and store results
    ticket_results = []
    
    for index, ticket_id in enumerate(ticket_ids, 1):
        print(f"\nProcessing ticket {ticket_id} ({index}/{len(ticket_ids)})...")
        try:
            # Get full ticket data with conversations
            ticket_data = get_ticket_with_conversations(ticket_id)
            
            # Format conversations for AI analysis
            conversation_text = format_conversation(ticket_data["conversations"])
            
            # Build the qualitative prompt for Gemini
            qualitative_prompt = build_qualitative_prompt(rubric_data)
            
            prompt_text = (
                f"{qualitative_prompt}\n\n"
                f"# Ticket Information\n"
                f"Ticket ID: {ticket_data['ticket_id']}\n"
                f"Subject: {ticket_data['subject']}\n"
                f"Priority: {ticket_data['priority']}\n"
                f"Status: {ticket_data['status']}\n"
                f"Created: {ticket_data['created_at']}\n"
                f"Service Level: {ticket_data['service_level']}\n\n"
                f"# Conversation History\n{conversation_text}"
            )

            # Call Gemini API
            print("Sending request to Gemini API (this may take a moment)...")
            gemini_response = call_gemini_api(prompt_text)
            gemini_response = sanitize_response(gemini_response)
            
            # Save raw response for debugging
            debugging_file = f"debug/gemini_response_{ticket_id}.txt"
            os.makedirs("debug", exist_ok=True)
            with open(debugging_file, "w", encoding='utf-8') as f:
                f.write(gemini_response)
            print(f"Saved raw Gemini response to {debugging_file}")
            
            # Parse the response to extract scores
            qualitative_scores = parse_gemini_response(gemini_response)
            
            # Add to results
            ticket_results.append({
                'ticket_data': ticket_data,
                'qualitative_scores': qualitative_scores
            })
            
        except Exception as e:
            error_message = str(e)
            sanitized_error = sanitize_response(error_message)
            logging.error(f"Ticket {ticket_id}: {sanitized_error}")
            print(f"Error processing ticket {ticket_id}: {sanitized_error}")
    
    # Create the summary at the top
    summary = create_summary(ticket_results)
    
    # Build the complete markdown with summary at the top
    combined_markdown = f"""# Multiple Ticket QA Analysis
Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

{summary}

---

"""
    
    # Add each ticket's detailed analysis
    for result in ticket_results:
        if 'ticket_data' in result and 'qualitative_scores' in result:
            markdown_output = format_markdown_with_scores(result['ticket_data'], result['qualitative_scores'])
            combined_markdown += f"\n{markdown_output}\n---\n"
        else:
            ticket_id = result.get('ticket_data', {}).get('ticket_id', 'Unknown')
            combined_markdown += f"""## Error Processing Ticket #{ticket_id}

Failed to process ticket completely. Check logs for details.

---

"""
    
    # Write output file
    with open(output_file, "w", encoding='utf-8') as f:
        f.write(combined_markdown)

    print(f"\nAnalysis complete! Results written to {output_file}")

if __name__ == "__main__":
    main()