# QA Tool Workflow Flow Chart

Below is a high-level flowchart of the main steps in the QA production script:

```mermaid
flowchart TD
    A[Start] --> B[Verify Env Vars]
    B --> C[Prompt for Ticket ID]
    C --> D[Fetch Ticket & Conversations]
    D --> E[Save Raw JSON]
    E --> F[Sanitize Data]
    F --> G[Generate Rubric Text]
    G --> H[Build Gemini Prompt]
    H --> I[Save Prompt File]
    I --> J[Call Gemini API]
    J --> K[Save Gemini Response]
    K --> L[Parse Response & Compute Scores]
    L --> M[Format Markdown Report]
    M --> N[Save Final Report]
    N --> O[End]
```

graph TD
    A[Manual Ticket Selection] --> B[Extract Ticket Data (Zendesk API)];
    B --> C{Save Raw Zendesk JSON?};
    C -- Yes/No --> D[Prepare/Clean Data];
    D --> E[Generate Gemini Prompt];
    E --> F(Save Prompt TXT):::output;
    E --> G[Call Gemini API (NLP Analysis: Yes/No/Partial + Explanation)];
    G --> H(Save Raw Response TXT):::output;
    G --> I[Parse Response & Calculate Scores (Python Script)];
    I --> J[Generate Markdown Report];
    J --> K(Save Report MD):::output;
    J --> L[Human Validation];
    L --> M[End];

    %% Styling for output files
    classDef output fill:#f9f,stroke:#333,stroke-width:2px;

    %% Optional: Show sequence of file saving if needed
    F -.-> G;
    H -.-> I;
    K -.-> L;