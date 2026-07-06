const MENU_MEDIA = "mc-download-media";
const MENU_LINK = "mc-download-link";
const MENU_SCAN = "mc-scan-page";
const OFFSCREEN_URL = "offscreen.html";

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: MENU_MEDIA,
      title: "Media Combiner: download media",
      contexts: ["image", "video", "audio"]
    });
    chrome.contextMenus.create({
      id: MENU_LINK,
      title: "Media Combiner: download link target",
      contexts: ["link"]
    });
    chrome.contextMenus.create({
      id: MENU_SCAN,
      title: "Media Combiner: scan page media",
      contexts: ["page"]
    });
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === MENU_MEDIA && info.srcUrl) {
    downloadUrl(info.srcUrl);
    return;
  }
  if (info.menuItemId === MENU_LINK && info.linkUrl) {
    downloadUrl(info.linkUrl);
    return;
  }
  if (info.menuItemId === MENU_SCAN && tab?.id) {
    sendToTab(tab.id, { type: "MC_SCAN_PAGE" });
  }
});

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (message?.type === "MC_DOWNLOAD_URL") {
    downloadUrl(message.url)
      .then((downloadId) => sendResponse({ ok: true, downloadId }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  if (message?.type === "MC_SAVE_CANDIDATES") {
    chrome.storage.local.set({
      lastCandidates: message.candidates || [],
      lastPageUrl: sender.tab?.url || "",
      lastSavedAt: new Date().toISOString()
    });
    sendResponse({ ok: true });
    return false;
  }

  if (message?.type === "MC_AUDIO_PROBE") {
    startTabAudioRecording({
      tabId: message.tabId,
      seconds: 8,
      filename: `media-combiner/probe-${timestampSlug()}.webm`
    })
      .then((result) => sendResponse({ ok: true, ...result }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  if (message?.type === "MC_AUDIO_START") {
    startTabAudioRecording({
      tabId: message.tabId,
      seconds: null,
      filename: `media-combiner/capture-${timestampSlug()}.webm`
    })
      .then((result) => sendResponse({ ok: true, ...result }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  if (message?.type === "MC_AUDIO_STOP") {
    sendToOffscreen({ type: "MC_OFFSCREEN_STOP" })
      .then((result) => sendResponse({ ok: true, ...result }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  if (message?.type === "MC_AUDIO_STATUS") {
    chrome.storage.local.get(["audioRecording"], (data) => {
      sendResponse({ ok: true, recording: Boolean(data.audioRecording) });
    });
    return true;
  }

  if (message?.type === "MC_OFFSCREEN_RECORDING_STARTED") {
    chrome.storage.local.set({ audioRecording: true });
    sendResponse({ ok: true });
    return false;
  }

  if (message?.type === "MC_OFFSCREEN_RECORDING_DONE") {
    chrome.storage.local.set({ audioRecording: false });
    downloadRecordingUrl(message.url, message.filename)
      .then((downloadId) => sendResponse({ ok: true, downloadId }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  return false;
});

async function startTabAudioRecording({ tabId, seconds, filename }) {
  if (!tabId) throw new Error("No active tab to capture.");
  await ensureOffscreenDocument();
  const streamId = await chrome.tabCapture.getMediaStreamId({ targetTabId: tabId });
  const result = await sendToOffscreen({
    type: "MC_OFFSCREEN_START",
    streamId,
    seconds,
    filename
  });
  await chrome.storage.local.set({ audioRecording: true });
  return result || {};
}

async function ensureOffscreenDocument() {
  if (await hasOffscreenDocument()) return;
  await chrome.offscreen.createDocument({
    url: OFFSCREEN_URL,
    reasons: ["USER_MEDIA"],
    justification: "Record audio from the active browser tab."
  });
}

async function hasOffscreenDocument() {
  if (chrome.offscreen.hasDocument) {
    return chrome.offscreen.hasDocument();
  }
  const contexts = await chrome.runtime.getContexts({
    contextTypes: ["OFFSCREEN_DOCUMENT"],
    documentUrls: [chrome.runtime.getURL(OFFSCREEN_URL)]
  });
  return contexts.length > 0;
}

function sendToOffscreen(message) {
  return chrome.runtime.sendMessage(message);
}

async function downloadUrl(url) {
  if (!url || url.startsWith("blob:")) {
    throw new Error("Blob URLs must be handled from the page context.");
  }
  return chrome.downloads.download({
    url,
    filename: `media-combiner/${suggestFilename(url)}`,
    conflictAction: "uniquify",
    saveAs: true
  });
}

async function downloadRecordingUrl(url, filename) {
  return chrome.downloads.download({
    url,
    filename,
    conflictAction: "uniquify",
    saveAs: true
  });
}

function suggestFilename(url) {
  try {
    const parsed = new URL(url);
    const name = decodeURIComponent(parsed.pathname.split("/").filter(Boolean).pop() || "");
    if (name) return sanitizeFilename(name);
  } catch {
  }
  return `download-${Date.now()}.bin`;
}

function sanitizeFilename(name) {
  return name.replace(/[<>:"/\\|?*\x00-\x1F]/g, "_").slice(0, 180);
}

function timestampSlug() {
  return new Date().toISOString().replace(/[:.]/g, "-");
}

function sendToTab(tabId, message) {
  chrome.tabs.sendMessage(tabId, message, () => {
    if (!chrome.runtime.lastError) return;
    chrome.scripting.executeScript(
      { target: { tabId }, files: ["content.js"] },
      () => chrome.tabs.sendMessage(tabId, message)
    );
  });
}
