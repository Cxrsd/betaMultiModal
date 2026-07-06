const statusElement = document.getElementById("status");
const resultsElement = document.getElementById("results");
const BRIDGE_URL = "http://127.0.0.1:8765";

document.getElementById("pick").addEventListener("click", () => {
  sendToActiveTab({ type: "MC_START_PICK" }, "Click an element on the page.");
});

document.getElementById("scan").addEventListener("click", () => {
  sendToActiveTab({ type: "MC_SCAN_PAGE" }, "Scanning page...");
});

document.getElementById("audioProbe").addEventListener("click", () => {
  sendAudioMessage("MC_AUDIO_PROBE", "Recording 8s probe...");
});

document.getElementById("audioStart").addEventListener("click", () => {
  sendAudioMessage("MC_AUDIO_START", "Recording current tab audio...");
});

document.getElementById("audioStop").addEventListener("click", () => {
  chrome.runtime.sendMessage({ type: "MC_AUDIO_STOP" }, (response) => {
    if (!response?.ok) {
      setStatus(response?.error || "Could not stop recording.");
      return;
    }
    setStatus("Recording stopped. Download should start.");
  });
});

document.getElementById("bridgeStatus").addEventListener("click", async () => {
  const response = await bridgeFetch("/audio/status");
  if (!response?.ok) return;
  setStatus(response.recording ? `Bridge recording: ${response.output}` : "Bridge is ready.");
});

document.getElementById("bridgeProbe").addEventListener("click", async () => {
  setStatus("Recording 8s FLAC probe...");
  const response = await bridgeFetch("/audio/probe", {
    method: "POST",
    body: JSON.stringify({ seconds: 8, trim: false })
  });
  if (!response?.ok) return;
  setStatus(`Probe saved: ${response.path}`);
});

document.getElementById("bridgeStart").addEventListener("click", async () => {
  const response = await bridgeFetch("/audio/start", {
    method: "POST",
    body: JSON.stringify({ trim: false })
  });
  if (!response?.ok) return;
  setStatus(`FLAC recording started: ${response.path}`);
});

document.getElementById("bridgeStop").addEventListener("click", async () => {
  const response = await bridgeFetch("/audio/stop", { method: "POST" });
  if (!response?.ok) return;
  setStatus(`FLAC saved: ${response.path}`);
});

chrome.storage.local.get(["lastCandidates", "lastSavedAt"], (data) => {
  renderResults(data.lastCandidates || []);
});

chrome.runtime.sendMessage({ type: "MC_AUDIO_STATUS" }, (response) => {
  if (response?.recording) setStatus("Tab audio recording is running.");
});

bridgeFetch("/health", { silent: true }).then((response) => {
  if (response?.ok && response.recording) {
    setStatus(`Bridge recording: ${response.output}`);
  }
});

async function sendToActiveTab(message, text) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    setStatus("No active tab.");
    return;
  }
  chrome.tabs.sendMessage(tab.id, message, (response) => {
    if (chrome.runtime.lastError) {
      injectAndRetry(tab.id, message, text);
      return;
    }
    setStatus(text);
    if (response?.count !== undefined) {
      chrome.storage.local.get(["lastCandidates"], (data) => {
        renderResults(data.lastCandidates || []);
      });
    }
  });
}

async function sendAudioMessage(type, text) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab?.id) {
    setStatus("No active tab.");
    return;
  }
  chrome.runtime.sendMessage({ type, tabId: tab.id }, (response) => {
    if (!response?.ok) {
      setStatus(response?.error || "Could not start tab audio capture.");
      return;
    }
    setStatus(text);
  });
}

function injectAndRetry(tabId, message, text) {
  chrome.scripting.insertCSS(
    { target: { tabId }, files: ["content.css"] },
    () => {
      chrome.scripting.executeScript(
        { target: { tabId }, files: ["content.js"] },
        () => {
          if (chrome.runtime.lastError) {
            setStatus("This page cannot be inspected.");
            return;
          }
          chrome.tabs.sendMessage(tabId, message, (response) => {
            if (chrome.runtime.lastError) {
              setStatus("This page cannot be inspected.");
              return;
            }
            setStatus(text);
            if (response?.count !== undefined) {
              chrome.storage.local.get(["lastCandidates"], (data) => {
                renderResults(data.lastCandidates || []);
              });
            }
          });
        }
      );
    }
  );
}

function setStatus(text) {
  statusElement.textContent = text;
}

async function bridgeFetch(path, options = {}) {
  const { silent, ...fetchOptions } = options;
  try {
    const response = await fetch(`${BRIDGE_URL}${path}`, {
      headers: { "Content-Type": "application/json" },
      ...fetchOptions
    });
    const payload = await response.json();
    if (!payload.ok && !silent) {
      setStatus(payload.error || "Bridge request failed.");
    }
    return payload;
  } catch {
    if (!silent) {
      setStatus("Bridge is not running. Start: media-combiner-bridge");
    }
    return null;
  }
}

function renderResults(candidates) {
  resultsElement.textContent = "";
  if (!candidates.length) {
    resultsElement.textContent = "No saved results yet.";
    return;
  }
  candidates.slice(0, 12).forEach((candidate) => {
    const row = document.createElement("div");
    row.className = "result";
    row.innerHTML = `
      <div class="kind">${escapeHtml(candidate.kind)}</div>
      <div class="url">${escapeHtml(candidate.url)}</div>
    `;
    resultsElement.appendChild(row);
  });
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[char]));
}
