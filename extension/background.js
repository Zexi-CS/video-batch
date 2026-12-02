const LOCAL = "http://127.0.0.1:8765";

chrome.action.onClicked.addListener(async (tab) => {
  if (!tab.id) return;
  try {
    await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
  } catch (error) {
    console.warn(error);
  }
  try {
    await chrome.tabs.sendMessage(tab.id, { type: "toggle" });
  } catch (error) {
    console.warn(error);
  }
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  const path = message.type === "preview" ? "/api/preview" : message.type === "enqueue" ? "/api/jobs" : message.type === "jobs" ? "/api/jobs" : message.type === "health" ? "/api/health" : "";
  if (!path) return;
  const method = message.type === "jobs" || message.type === "health" ? "GET" : "POST";
  fetch(LOCAL + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: method === "POST" ? JSON.stringify(message.body || {}) : undefined,
  })
    .then(async (response) => {
      const data = await response.json();
      sendResponse({ ok: response.ok, data });
    })
    .catch((error) => sendResponse({ ok: false, error: String(error) }));
  return true;
});
