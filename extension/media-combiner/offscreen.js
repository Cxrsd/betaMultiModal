let recorder = null;
let stream = null;
let audioContext = null;
let chunks = [];
let currentFilename = "";
let stopTimer = null;
let lastObjectUrl = "";

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "MC_OFFSCREEN_START") {
    startRecording(message)
      .then((result) => sendResponse({ ok: true, ...result }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  if (message?.type === "MC_OFFSCREEN_STOP") {
    stopRecording()
      .then((result) => sendResponse({ ok: true, ...result }))
      .catch((error) => sendResponse({ ok: false, error: String(error) }));
    return true;
  }

  return false;
});

async function startRecording({ streamId, seconds, filename }) {
  if (recorder?.state === "recording") {
    throw new Error("A tab audio recording is already running.");
  }

  chunks = [];
  currentFilename = filename || `media-combiner/capture-${Date.now()}.webm`;

  stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      mandatory: {
        chromeMediaSource: "tab",
        chromeMediaSourceId: streamId
      }
    },
    video: false
  });

  // tabCapture mutes the tab for the user unless we route the stream back.
  audioContext = new AudioContext();
  audioContext.createMediaStreamSource(stream).connect(audioContext.destination);

  const mimeType = chooseMimeType();
  recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
  recorder.ondataavailable = (event) => {
    if (event.data?.size) chunks.push(event.data);
  };
  recorder.onstop = onRecorderStop;
  recorder.start(1000);

  chrome.runtime.sendMessage({ type: "MC_OFFSCREEN_RECORDING_STARTED" });

  if (seconds) {
    stopTimer = setTimeout(() => {
      stopRecording().catch(() => {});
    }, seconds * 1000);
  }

  return { recording: true, mimeType: recorder.mimeType };
}

function stopRecording() {
  return new Promise((resolve, reject) => {
    if (!recorder || recorder.state !== "recording") {
      cleanup();
      resolve({ recording: false });
      return;
    }

    recorder.addEventListener("stop", () => resolve({ recording: false }), { once: true });
    recorder.addEventListener("error", (event) => reject(event.error || new Error("Recorder error")), { once: true });
    recorder.stop();
  });
}

async function onRecorderStop() {
  const blob = new Blob(chunks, { type: recorder.mimeType || "audio/webm" });
  if (lastObjectUrl) URL.revokeObjectURL(lastObjectUrl);
  lastObjectUrl = URL.createObjectURL(blob);
  chrome.runtime.sendMessage({
    type: "MC_OFFSCREEN_RECORDING_DONE",
    filename: currentFilename,
    url: lastObjectUrl,
    size: blob.size
  });
  cleanup();
}

function cleanup() {
  clearTimeout(stopTimer);
  stopTimer = null;
  stream?.getTracks().forEach((track) => track.stop());
  stream = null;
  audioContext?.close().catch(() => {});
  audioContext = null;
  recorder = null;
  chunks = [];
  currentFilename = "";
}

function chooseMimeType() {
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus"
  ];
  return candidates.find((candidate) => MediaRecorder.isTypeSupported(candidate)) || "";
}
