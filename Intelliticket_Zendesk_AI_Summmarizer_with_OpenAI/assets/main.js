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
  const ticketConvo = await client.get("ticket.conversation");
  let convoArray = ticketConvo["ticket.conversation"];

  // Keep only the last 10 messages to prevent exceeding token limits
  if (convoArray.length > 10) {
    convoArray = convoArray.slice(-10);
  }
  
  return JSON.stringify(convoArray);
}

async function getPrompt(convo) {
  return `
Summarize the following customer service interaction.
Detect the customer's sentiment and extract any key dates,
places, or products in the following format.

Summary:
Customer sentiment:
Key Information:

${convo}`;
}

async function getSummary(prompt) {
  console.log("Sending request to OpenAI...");
  client.invoke('notify', 'Sending request to OpenAI...', 'notice');
  const startTime = performance.now();

  const options = {
    url: "https://api.openai.com/v1/chat/completions",
    type: "POST",
    contentType: "application/json",
    headers: {
      Authorization: "Bearer {{setting.openAiApiToken}}",
    },
    data: JSON.stringify({
      model: "gpt-4-turbo", // Upgraded model for better performance
      messages: [{ role: "user", content: prompt }],
      max_tokens: 500,
    }),
    secure: true,
  };
  
  const response = await client.request(options);
  const endTime = performance.now();
  console.log("OpenAI Response Time:", (endTime - startTime) / 1000, "seconds");

  return response.choices[0].message.content.trim();
}

client.on("app.registered", () => {
  client.invoke("resize", { width: "100%", height: "400px" });
});
