#!/usr/bin/env python3
import os
import sys
import json
import re
import logging
import requests
import csv
from dotenv import load_dotenv, find_dotenv
from datetime import datetime

# Load environment variables
dotenv_path = find_dotenv()
if dotenv_path:
    load_dotenv(dotenv_path)
else:
    print("Warning: .env file not found; relying on system environment variables.")

# Configuration from environment
GEMINI_API_KEY    = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL      = os.getenv("GEMINI_MODEL", "gemini-2.0-pro-exp-02-05")  # Gemini 2.0 Pro Experimental
ZENDESK_SUBDOMAIN = os.getenv("ZENDESK_SUBDOMAIN")
ZENDESK_EMAIL     = os.getenv("ZENDESK_EMAIL")
ZENDESK_API_TOKEN = os.getenv("ZENDESK_API_TOKEN")

# Ensure directories exist
for d in ("logs", "reports"):
    os.makedirs(d, exist_ok=True)

# Configure logging
logging.basicConfig(
    filename='logs/qa_tool.log',
    level=logging.ERROR,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Baked-in rubric instead of loading from CSV
BAKED_RUBRIC = [
    {"Category": "Process", "Weighting": "10%", "Question": "Were the correct steps taken to complete this process/task?"},
    {"Category": "Accuracy", "Weighting": "30%", "Question": "Did the associate correctly understand the submitted questions/concerns?"},
    {"Category": "Resolution", "Weighting": "33%", "Question": "Did the associate correctly resolve all the submitted questions/concerns?"},
    {"Category": "Expectations", "Weighting": "34%", "Question": "Did the associate establish clear/correct expectations for the customer?"},
    {"Category": "Escalation", "Weighting": "20%", "Question": "Was the issue correctly escalated? If so, was the issue escalated to the correct team or tier?"},
    {"Category": "Details", "Weighting": "50%", "Question": "Was the team that the issue was escalated to given the correct details and context?"},
    {"Category": "Research", "Weighting": "20%", "Question": "Did the associate provide clear and detailed internal notes for future reference?"},
    {"Category": "Thoroughness", "Weighting": "50%", "Question": "Did the associate conduct a thorough investigation to identify the root cause of the issue?"},
    {"Category": "Timeliness", "Weighting": "20%", "Question": "Did the associate effectively provide updates to the customer in a timely manner during the investigation process?"},
    {"Category": "Timely Resolution", "Weighting": "50%", "Question": "Did the associate resolve the request within the established SLA timeframe?"}
]

def generate_rubric_text(rubric_items: list) -> str:
    """Generate a formatted rubric text from a list of rubric items."""
    lines = []
    for item in rubric_items:
        category = item.get('Category', '').strip()
        weighting = item.get('Weighting', '').strip()
        question = item.get('Question', '').strip()
        lines.append(f'- {category} ({weighting}): {question}')
    return '\n'.join(lines)

def verify_env_variables():
    missing = [v for v in ("GEMINI_API_KEY", "ZENDESK_SUBDOMAIN", "ZENDESK_EMAIL", "ZENDESK_API_TOKEN") if not os.getenv(v)]
    if missing:
        print(f"Error: Missing environment variables: {', '.join(missing)}")
        print("Please add them to your .env file or export them in your shell.")
        sys.exit(1)

def prompt_for_ticket_id():
    print("\n=== Zendesk QA Analysis Tool ===")
    while True:
        tid = input("Enter Zendesk ticket ID to analyze: ").strip()
        if tid.isdigit():
            return tid
        print("Invalid ticket ID. Please enter a numeric ID.")

def clean_message(msg: str) -> str:
    if not msg:
        return ""
    msg = re.sub(r"(?:Thanks|Regards|Best regards|Cheers|Sincerely)[\s\S]*$", "", msg, flags=re.IGNORECASE)
    msg = re.sub(r"http[s]?://\S+", "", msg)
    msg = re.sub(r"<[^>]+>", "", msg)
    msg = re.sub(r"\n\s*\n", "\n\n", msg)
    return msg.strip()

def get_ticket_with_conversations(ticket_id: str) -> dict:
    base = f"https://{ZENDESK_SUBDOMAIN}/api/v2/tickets/{ticket_id}"
    # Metadata
    t_resp = requests.get(f"{base}.json", auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
    t_resp.raise_for_status()
    ticket = t_resp.json().get('ticket', {})
    
    # Get assignee details if there is an assignee
    assignee_id = ticket.get('assignee_id')
    assignee_name = 'Unassigned'
    if assignee_id:
        user_resp = requests.get(
            f"https://{ZENDESK_SUBDOMAIN}/api/v2/users/{assignee_id}.json",
            auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN)
        )
        if user_resp.ok:
            assignee_name = user_resp.json().get('user', {}).get('name', 'Unknown')

    # Main comments
    c_resp = requests.get(f"{base}/comments.json", auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
    c_resp.raise_for_status()
    comments = c_resp.json().get('comments', [])
    
    # Side convo list
    s_resp = requests.get(f"{base}/side_conversations.json", auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
    s_resp.raise_for_status()
    side_list = s_resp.json().get('side_conversations', [])
    entries = []
    for cm in comments:
        entries.append({'type':'main','created_at':cm.get('created_at',''),'body':cm.get('body',''),'plain_body':cm.get('plain_body','')})
    for sd in side_list:
        sid = sd.get('id')
        ev_resp = requests.get(f"{base}/side_conversations/{sid}/events.json", auth=(f"{ZENDESK_EMAIL}/token", ZENDESK_API_TOKEN))
        ev_resp.raise_for_status()
        for ev in ev_resp.json().get('events', []):
            msg_dict = ev.get('message') or {}
            actor_dict = ev.get('actor') or {}
            entries.append({
                'type': 'side',
                'side_conversation_id': sid,
                'created_at': ev.get('created_at',''),
                'message': clean_message(msg_dict.get('body','')),
                'actor': actor_dict.get('name','Unknown')
            })
    
    # Custom fields
    svc, rsla, rsla_reason = 'N/A','N/A','N/A'
    for fld in ticket.get('custom_fields', []):
        fid = fld.get('id')
        if fid == 30716818406171: svc = fld.get('value','N/A')
        if fid == 47852747:            rsla = fld.get('value','N/A')
        if fid == 31571116929435:     rsla_reason = fld.get('value','N/A')
    return {
        'ticket_id': ticket.get('id',''),
        'subject': ticket.get('subject',''),
        'description': ticket.get('description',''),
        'status': ticket.get('status',''),
        'priority': ticket.get('priority',''),
        'created_at': ticket.get('created_at',''),
        'updated_at': ticket.get('updated_at',''),
        'assignee_name': assignee_name,
        'service_level': svc,
        'rsla_breached': rsla,
        'rsla_breached_reason': rsla_reason,
        'conversations': entries
    }

def sanitize_zendesk_data(data):
    if isinstance(data, dict): return {k:sanitize_zendesk_data(v) for k,v in data.items()}
    if isinstance(data, list): return [sanitize_zendesk_data(v) for v in data]
    if isinstance(data, str):
        data = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}","[EMAIL REDACTED]",data)
        data = re.sub(r"[0-9]{3}[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}","[PHONE REDACTED]",data)
        return data
    return data

def sanitize_response(text: str) -> str:
    if not text: return text
    for pat,rep in [(r'key=[^&\s]*','key=[REDACTED]'),(r'token=[^&\s]*','token=[REDACTED]'),(r'https?://[^\s]*','[REDACTED-URL]')]:
        text = re.sub(pat,rep,text)
    return text

def call_gemini_api(prompt_text: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    payload = {'contents':[{'parts':[{'text':prompt_text}]}],'generationConfig':{'temperature':0.2,'topP':0.8,'maxOutputTokens':8192}}
    resp = requests.post(url,json=payload)
    resp.raise_for_status()
    return resp.json()['candidates'][0]['content']['parts'][0]['text']

def parse_gemini_response(response_text: str) -> dict:
    """Parse the Gemini response and compute scores."""
    scores = {"categories":{},"total_score":0}
    category_pattern = r'###\s+(.*?)\s+\((\d+)%\)'
    question_pattern = r'\d+\.\s+\*\*Question:\*\*\s+(.*?)\n\s+\*\*Answer:\*\*\s+(Yes|No|Partial)\s*-\s*(.*)'
    current_category = None
    total_weighted = 0
    total_weight = 0
    lines = response_text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        cm = re.search(category_pattern, line)
        if cm:
            current_category = cm.group(1)
            weight = float(cm.group(2))
            scores['categories'][current_category] = {'weight': weight, 'questions': [], 'score': 0}
            total_weight += weight
            i += 1
            continue

        if i + 1 < len(lines) and current_category:
            combined = line + "\n" + lines[i+1]
            qm = re.search(question_pattern, combined)
            if qm:
                question = qm.group(1).strip()
                answer = qm.group(2).strip()
                exp = qm.group(3).strip()
                sc = 100 if answer == 'Yes' else 50 if answer == 'Partial' else 0
                scores['categories'][current_category]['questions'].append({
                    'question': question,
                    'answer': answer,
                    'explanation': exp,
                    'score': sc
                })
                i += 2
                continue
        i += 1

    for cat, data in scores['categories'].items():
        if data['questions']:
            avg = sum(q['score'] for q in data['questions']) / len(data['questions'])
            data['score'] = avg
            total_weighted += avg * data['weight']
    if total_weight > 0:
        scores['total_score'] = total_weighted / total_weight
    return scores

def format_markdown_with_scores(ticket_data: dict, scores: dict) -> str:
    md = f"## Quality Evaluation: Ticket #{ticket_data['ticket_id']}\n\n"  
    md += "### Ticket Metadata\n"
    md += "| Field | Value |\n|-------|-------|\n"
    for fld in ['ticket_id', 'subject', 'assignee_name', 'priority', 'status', 'service_level', 'rsla_breached', 'rsla_breached_reason']:
        md += f"| **{fld.replace('_',' ').title()}** | {ticket_data.get(fld,'')} |\n"
    
    md += "\n## Qualitative Analysis\n\n"
    for cat,data in scores['categories'].items():
        md += f"### {cat} ({data['weight']}%) - Score: {data['score']:.1f}%\n\n"
        for idx,q in enumerate(data['questions'],1):
            md += f"{idx}. **Question:** {q['question']}  \n"
            md += f"   **Answer:** {q['answer']} - {q['explanation']}  \n"
            md += f"   **Score:** {q['score']}%\n\n"
    
    md += "\n## Score Summary\n\n"
    md += "| Category | Weight | Score |\n|----------|--------|-------|\n"
    for cat, data in scores['categories'].items():
        md += f"| {cat} | {data['weight']}% | {data['score']:.1f}% |\n"
    
    md += f"\n### **Total Qualitative Score: {scores['total_score']:.1f}%**\n"
    return md

def create_summary(ticket_results: list) -> str:
    """Create a summary of all analyzed tickets."""
    if not ticket_results:
        return "No tickets were successfully analyzed."
    
    # Calculate averages per category across all tickets
    category_averages = {}
    all_scores = []
    
    for result in ticket_results:
        if 'scores' not in result:
            continue
            
        scores = result['scores']
        all_scores.append(scores['total_score'])
        
        for category, data in scores['categories'].items():
            if category not in category_averages:
                category_averages[category] = {
                    'scores': [],
                    'weight': data['weight']
                }
            category_averages[category]['scores'].append(data['score'])
    
    # Calculate the overall average score
    overall_average = sum(all_scores) / len(all_scores) if all_scores else 0
    
    # Create summary markdown
    summary = f"""# QA Analysis Summary
Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

## Overview
- **Number of Tickets Reviewed:** {len(ticket_results)}
- **Average Overall Score:** {overall_average:.1f}%

## Category Averages
| Category | Weight | Average Score |
|----------|--------|--------------|
"""
    
    for category, data in category_averages.items():
        avg = sum(data['scores']) / len(data['scores']) if data['scores'] else 0
        summary += f"| {category} | {data['weight']}% | {avg:.1f}% |\n"
    
    summary += "\n## Individual Ticket Scores\n"
    summary += "| Ticket ID | Subject | Score |\n"
    summary += "|-----------|---------|-------|\n"
    
    for result in ticket_results:
        if 'ticket' in result and 'scores' in result:
            ticket = result['ticket']
            score = result['scores']['total_score']
            subject = ticket.get('subject', '')[:50] + ('...' if len(ticket.get('subject', '')) > 50 else '')
            summary += f"| {ticket['ticket_id']} | {subject} | {score:.1f}% |\n"
    
    return summary

def process_ticket(ticket_id: str) -> tuple:
    """Process a single ticket and return both markdown and scores."""
    # Get ticket data
    raw = get_ticket_with_conversations(ticket_id)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # Save raw Zendesk data
    raw_file = f"reports/raw_zendesk_{ticket_id}_{timestamp}.json"
    with open(raw_file, 'w', encoding='utf8') as f:
        json.dump(raw, f, indent=4)
    
    # Clean and process ticket data
    td = sanitize_zendesk_data(raw)
    convos = []
    for it in td['conversations']:
        if it['type']=='side':
            txt = clean_message(it['message'])
        else:
            txt = clean_message(it.get('body','') or it.get('plain_body',''))
        if txt:
            label = f"Side Conversation {it['side_conversation_id']}: " if it['type']=='side' else ''
            convos.append(f"{label}{txt}")
    convo_txt = "\n\n".join(convos)

    # Generate rubric text and build prompt
    rubric_text = generate_rubric_text(BAKED_RUBRIC)
    prompt = f"""# Qualitative Analysis

Below is a rubric and conversation history for evaluating a support ticket. Please produce an evaluation in the exact following format:

For each rubric item, output a section exactly as follows:

### <Category> (<Weighting>%)
1. **Question:** <Question text as provided in the rubric>
   **Answer:** <Yes|No|Partial> - <Your explanation>

Use the following scoring rules: Yes = 100%, Partial = 50%, No = 0%.

Rubric:
{rubric_text}

# Conversation History
{convo_txt}
"""

    # Save Gemini prompt
    prompt_file = f"reports/gemini_prompt_{ticket_id}.txt"
    with open(prompt_file, 'w', encoding='utf8') as f:
        f.write(prompt)

    try:
        # Call Gemini API
        resp_raw = call_gemini_api(prompt)
        resp_clean = sanitize_response(resp_raw)
        
        # Save Gemini response
        response_file = f"reports/gemini_response_{ticket_id}.txt"
        with open(response_file, 'w', encoding='utf8') as f:
            f.write(resp_clean)

        # Parse response and generate markdown
        scores = parse_gemini_response(resp_clean)
        markdown = format_markdown_with_scores(td, scores)
        return td, scores, markdown
    except Exception as e:
        error_msg = f"## Error Processing Ticket #{ticket_id}\n\nFailed: {sanitize_response(str(e))}"
        return td, None, error_msg

def read_tickets_from_csv(csv_path: str) -> list:
    """Read ticket IDs from a CSV file."""
    ticket_ids = []
    try:
        with open(csv_path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if 'ticket_id' in row and row['ticket_id'].strip().isdigit():
                    ticket_ids.append(row['ticket_id'].strip())
        return ticket_ids
    except Exception as e:
        logging.error(f"Error loading ticket IDs from CSV: {e}")
        print(f"Error loading ticket IDs from CSV: {e}")
        return []

def main():
    verify_env_variables()

    print("\n=== Zendesk QA Analysis Tool ===")
    while True:
        mode = input("Enter mode (1 for single ticket, 2 for multiple tickets): ").strip()
        if mode in ('1', '2'):
            break
        print("Invalid mode. Please enter 1 or 2.")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ticket_results = []

    if mode == '1':
        # Single ticket mode
        tid = prompt_for_ticket_id()
        td, scores, md = process_ticket(tid)
        out = f"reports/QA_Production_Q2.2025_{tid}_{timestamp}.md"
        with open(out,'w',encoding='utf8') as of:
            of.write(md)
        print(f"\n✅ Analysis complete! Written to {out}")
    else:
        # Multiple tickets mode
        csv_path = "Bulk_QA.csv"
        if not os.path.exists(csv_path):
            print(f"Error: {csv_path} not found. Please create it with a ticket_id column.")
            return

        ticket_ids = read_tickets_from_csv(csv_path)
        if not ticket_ids:
            print("No valid ticket IDs found in CSV. Please check the file format.")
            return

        print(f"\nProcessing {len(ticket_ids)} tickets...")
        
        for i, tid in enumerate(ticket_ids, 1):
            print(f"\nProcessing ticket {tid} ({i}/{len(ticket_ids)})...")
            try:
                td, scores, md = process_ticket(tid)
                ticket_results.append({
                    'ticket': td,
                    'scores': scores,
                    'markdown': md
                })
            except Exception as e:
                print(f"Error processing ticket {tid}: {str(e)}")
                logging.error(f"Error processing ticket {tid}: {str(e)}")

        # Generate combined report with summary
        summary = create_summary(ticket_results)
        combined_md = f"{summary}\n\n---\n\n"
        
        for result in ticket_results:
            combined_md += f"\n{result['markdown']}\n---\n"

        out = f"reports/QA_Production_Q2.2025_Multiple_{timestamp}.md"
        with open(out,'w',encoding='utf8') as of:
            of.write(combined_md)
        print(f"\n✅ Analysis complete! Results written to {out}")

if __name__ == "__main__":
    main()