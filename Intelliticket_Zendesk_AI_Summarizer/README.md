# IntelliTicket powered by Gemini

## Overview

**IntelliTicket powered by Gemini** is a Zendesk app that summarizes support ticket conversations directly within the ticket sidebar. It harnesses the power of Google Gemini Pro to deliver rapid, accurate, and concise summaries of customer interactions.  IntelliTicket is designed to empower support agents to quickly grasp ticket context, understand customer sentiment, and pinpoint key information, ultimately accelerating ticket resolution and enhancing efficiency.

## Features

*   **Automated Ticket Summarization:**  Generates summaries of Zendesk ticket conversations with a single click using **IntelliTicket powered by Gemini**.
*   **Gemini Pro Powered:**  Core summarization engine is driven by the Google Gemini Pro model for high-quality and technically accurate summaries.
*   **Sentiment Detection:**  **IntelliTicket** identifies and highlights the customer's sentiment within the conversation (e.g., positive, negative, neutral).
*   **Key Information Extraction:**  **IntelliTicket** extracts key dates, places, and products mentioned in the conversation for quick reference.
*   **Customizable Prompt:** The prompt sent to Gemini Pro (used by **IntelliTicket**) can be adjusted (in `main.js`) to fine-tune the summary output as needed.
*   **User-Friendly Interface:**  Simple "Summarize Ticket" button within the **IntelliTicket** Zendesk sidebar app.
*   **Rate Limit Considerations:**  **IntelliTicket** is designed to be mindful of API rate limits (though explicit rate limit handling is not yet implemented in this minimal version - see "Future Enhancements").

## Installation

1.  **Download the App Files:**  Ensure you have all the necessary files for **IntelliTicket powered by Gemini**:
    *   `manifest.json`
    *   `main.js`
    *   `iframe.html`
    *   `en.json`
    *   `README.md` (this file)

2.  **Zip the App Files:** Create a ZIP archive containing **all four files** (`manifest.json`, `main.js`, `iframe.html`, `en.json`) at the root level of the archive.  **Do not include the `README.md` in the ZIP file for Zendesk app upload.**

3.  **Upload to Zendesk:**
    *   Log in to your Zendesk Admin Center.
    *   Navigate to **Admin Center > Apps > Manage Apps**.
    *   Click the **"Upload app"** button in the top right corner.
    *   Upload the ZIP file you created.

## Configuration

1.  **Get a Gemini API Key:**
    *   You need a Google Gemini API key to use **IntelliTicket powered by Gemini**. If you don't have one, follow these steps:
        *   Go to [Google AI Studio](https://aistudio.google.com/app/apikey).
        *   Create or select a Google Cloud project.
        *   Enable the "Generative Language API" for your project if you haven't already.
        *   Click "Create API key" and create a new API key.
        *   **Important:** Restrict your API key to the "Generative Language API" for security. Consider further restrictions if needed.
        *   **Copy your Gemini API key.**

2.  **Enter API Key in Zendesk App Settings:**
    *   In Zendesk Admin Center, go to **Admin Center > Apps > Manage Apps**.
    *   Locate your "IntelliTicket" app in the list of installed apps.
    *   Click on the app to open its settings.
    *   You will see a setting labeled "API key" (or potentially "OpenAI API key" if you haven't renamed the parameter - it will still work with **IntelliTicket powered by Gemini**).
    *   **Paste your Gemini API key** into this field.
    *   Click **"Save"** to save the app settings.

## Usage

1.  **Open a Zendesk Support Ticket.**
2.  **Locate the "Conversation summary" app** (which is **IntelliTicket powered by Gemini**) in the ticket sidebar (right-hand side).
3.  **Click the "Summarize Ticket" button.**
4.  **Wait a moment for the summary to generate.** The summary from **IntelliTicket powered by Gemini** will appear in the app container in the sidebar.
5.  **Review the Summary:** The summary from **IntelliTicket powered by Gemini** will include:
    *   A concise summary of the ticket conversation.
    *   Customer sentiment detected in the conversation.
    *   Key information extracted (dates, places, products).

## Model Information

*   **AI Model:** Google Gemini Pro (powering **IntelliTicket**)
*   **Reason for Model Choice:** Gemini Pro was chosen for **IntelliTicket powered by Gemini** due to its excellent balance of:
    *   **Accuracy:**  Provides high-quality and technically accurate summaries, suitable for complex support tickets.
    *   **Speed:** Offers fast response times for efficient summarization.
    *   **Cost-Effectiveness:** Generally more cost-effective than the most advanced models like GPT-4 Turbo, making it suitable for production use with **IntelliTicket**.

## Rate Limits and Usage Considerations

*   **Gemini Pro API Rate Limits:** Be aware that the Gemini Pro API (used by **IntelliTicket powered by Gemini**, and free tiers if applicable) may have rate limits and request limits.
*   **Monitor Usage:** If you anticipate high volumes of ticket summarizations with **IntelliTicket**, monitor your API usage in your Google Cloud Console to ensure you stay within any applicable limits.
*   **Error Handling (Minimal Version):** This version of **IntelliTicket** has basic error handling for API requests, but does not yet include sophisticated rate limit retry or queuing mechanisms.

## Future Enhancements (Potential)

*   **Explicit Rate Limit Handling:** Implement more robust rate limit handling with retry logic and/or request queuing in **IntelliTicket** to improve resilience and user experience under heavy load.
*   **Customizable Prompt via App Settings:**  Allow administrators to customize the prompt sent to Gemini Pro (by **IntelliTicket**) directly through the Zendesk app settings UI.
*   **Summary Formatting Options:**  Provide options to customize the format of the summary output in **IntelliTicket** (e.g., bullet points, different sections).
*   **Language Support:**  Explore and potentially add support for summarizing tickets in multiple languages within **IntelliTicket**.
*   **Integration with Zendesk Agent Workspace:**  Optimize **IntelliTicket** for use within the Zendesk Agent Workspace interface.

## Author

*   Ken Nowell (`nowell.kenneth@gmail.com`)

## License

[Optional: Add a license if you wish, e.g., MIT License]

---

**Disclaimer:** **IntelliTicket powered by Gemini** is provided as-is.  Use of the Google Gemini API is subject to Google's terms of service and pricing.  Please monitor your API usage and costs.