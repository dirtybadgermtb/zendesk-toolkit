Intelliticket Powered by GPT 4.0 Turbo
A Zendesk sidebar app that uses OpenAI's ChatGPT to summarize support ticket conversations. This app is designed to help support agents quickly understand the context of customer interactions by generating concise summaries of ticket conversations.

Features
Summarizes ticket conversations in real-time using OpenAI's GPT-4.0-turbo.
Detects customer sentiment and extracts key information such as dates, locations, and product details.
Automatically updates the summary whenever the ticket conversation changes.
Installation Instructions
Ensure you have the following prerequisites:

A Zendesk account with the appropriate plan (Growth plan or higher).
An OpenAI API key.
Zendesk Command Line Interface (ZCLI) installed and authenticated.
Clone this repository:

bash
Copy code
git clone <repository_url>
cd ticket-summarizer-gpt
Install dependencies (if applicable).

Add your OpenAI API key to the app during installation:

Use zcli apps:create to upload and install the app.
Provide the OpenAI API key when prompted.
Enable the app in Zendesk's Admin Center:

Navigate to Apps and integrations > Zendesk Support apps.
Locate the Ticket Summarizer GPT app and enable it.
Files Overview
iframe.html
Contains the app's UI structure, including where the summary is displayed. Details in file.

main.js
Handles the app's functionality, including fetching ticket conversations, generating prompts, and communicating with the OpenAI API. Details in file.

manifest.json
Defines app metadata, secure settings, and the location of the sidebar app. Details in file.

en.json
Provides localization and user-visible text for the app's interface. Details in file.

Example Workflow
Open a support ticket in Zendesk's Agent Workspace.
View the "Ticket Summarizer GPT" app in the sidebar.
The app fetches and displays a summarized version of the ticket conversation, along with sentiment and key information.
Known Issues
Ensure the OpenAI API key is valid and has sufficient credits.
The app may not function if the Zendesk API rate limits are exceeded.
Contributions
Pull requests are welcome! For significant changes, please open an issue first to discuss what you would like to change.

Bug reports and feature requests can be submitted via the repository's Issues page.

Pushing Updates to GitHub
To push your updates to GitHub, follow these steps:

1. Initialize a Git repository (if not already done):
    ```sh
    git init
    ```

2. Add the remote repository URL:
    ```sh
    git remote add origin https://github.com/dirtybadgermtb/Ticket-Summarizer-GPT.git
    ```

3. Add your changes to the staging area:
    ```sh
    git add .
    ```

4. Commit your changes:
    ```sh
    git commit -m "Your commit message"
    ```

5. Push your changes to the remote repository:
    ```sh
    git push origin main
    ```












