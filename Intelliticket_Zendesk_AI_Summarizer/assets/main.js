const client = ZAFClient.init();

async function updateSummary() {
  const convo = await getTicketConvo();
  const prompt = await getPrompt(convo);
  const summary = await getSummary(prompt);
  const container = document.getElementById("container");
  container.innerText = summary;
  const button = document.getElementById("summarize-button");
  if (button) {
    button.innerText = "Summarize Ticket";
    button.disabled = false;
  }
}

document.addEventListener("DOMContentLoaded", function() {
  const container = document.getElementById("container");
  if (container) container.innerText = "";

  const button = document.createElement("button");
  button.id = "summarize-button";
  button.innerText = "Summarize Ticket";
  button.style.marginTop = "10px";
  button.style.padding = "8px 12px";
  button.style.fontSize = "14px";
  button.style.fontWeight = "bold";
  button.style.borderRadius = "5px";
  button.style.backgroundColor = "#0052CC";
  button.style.color = "white";
  button.style.border = "none";
  button.style.cursor = "pointer";
  button.onmouseover = function() { button.style.backgroundColor = "#003D99"; };
  button.onmouseout = function() { button.style.backgroundColor = "#0052CC"; }
  button.onclick = async function() {
    button.innerText = "Summarizing...";
    button.disabled = true;
    await updateSummary();
  };

  const parent = document.getElementById("container");
  if (parent) parent.insertAdjacentElement("beforebegin", button);
});

async function getTicketConvo() {
  const ticketConvo = await client.get('ticket.conversation');
  let convoArray = ticketConvo["ticket.conversation"];

  // Keep only the last 10 messages to prevent exceeding token limits
  if (convoArray.length > 10) {
    convoArray = convoArray.slice(-10);
  }

  return JSON.stringify(convoArray);
}

async function getPrompt(convo) {
  return `
Summarize the following customer service interaction, **prioritizing brevity and focusing on the most impactful details.**

Specifically, focus on:
* ... (Keep the existing bullet points)

In the "Steps Taken by Customer and Support Team" sections, **summarize the *overall* actions taken rather than listing every individual step.**

After the summary, provide a "Key Information" section with the following format:

... (Keep the existing format, but add the following to the beginning)

**Be concise.  Include only the most critical dates and essential technical terms.**

Interaction:

${convo}`;
}

async function getSummary(prompt) {
  console.log("Sending request to Gemini..."); // Updated log
  client.invoke('notify', 'Sending request to Gemini...', 'notice'); // Updated notification
  const startTime = performance.now();

  const apiKey = '{{setting.geminiApiToken}}'; // Updated setting name

  const options = {
    url: 'https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash-thinking-exp-01-21:generateContent?key=' + apiKey, // Updated Gemini API Endpoint
    type: 'POST',
    contentType: 'application/json',
    headers: {
      // No Authorization header needed for API key in URL
    },
    data: JSON.stringify({
      contents: [{
        parts: [{ text: prompt }] // Gemini expects content in 'parts'
      }]
    }),
    secure: true,
  };

  const response = await client.request(options);
  const endTime = performance.now();
  console.log('Gemini Response Time:', (endTime - startTime) / 1000, 'seconds');

  // Gemini response structure is different. Adjust to extract the text.
  try {
    let summaryText = response.candidates[0].content.parts[0].text.trim();
    summaryText = summaryText.replace(/^- /gm, '• '); // Replace asterisks with bullets
    return summaryText;
  } catch (error) {
    console.error('Error parsing Gemini response:', error);
    client.invoke('notify', 'Error processing Gemini response. Check console.', 'error');
    return "Error summarizing ticket."; // Handle errors gracefully
  }
}

client.on("app.registered", () => {
  client.invoke("resize", { width: "100%", height: "400px" });
});