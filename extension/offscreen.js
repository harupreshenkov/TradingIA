const SERVER = "http://127.0.0.1:8765";
const EXTENSION_ID = chrome.runtime.id;
const JPEG_QUALITY = 0.62;
const video = document.getElementById("capture");

let stream = null;
let capturedTabId = null;
let capturedTitle = "";
let frameTimer = null;
let controlTimer = null;
let sendingFrame = false;
let stopping = false;
let lastServerSuccessAt = 0;
let frameIntervalMs = 200;
let maxFrameWidth = 1280;
let sample = {};
function applyServerConfig(control) {
  const validIntervals = [100, 200, 333, 500, 1000];
  const validWidths = [640, 960, 1280];
  const nextInterval = validIntervals.includes(Number(control.frame_interval_ms))
    ? Number(control.frame_interval_ms) : 200;
  const nextWidth = validWidths.includes(Number(control.max_width))
    ? Number(control.max_width) : 1280;
  if (nextInterval !== frameIntervalMs) {
    frameIntervalMs = nextInterval;
    if (frameTimer !== null) {
      clearInterval(frameTimer);
      frameTimer = setInterval(sendFrame, frameIntervalMs);
    }
  }
  maxFrameWidth = nextWidth;
}

function startFrameTimer() {
  clearInterval(frameTimer);
  frameTimer = setInterval(sendFrame, frameIntervalMs);
}

function canvasBlob(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("No se pudo codificar el JPEG.")),
      "image/jpeg", JPEG_QUALITY);
  });
}

async function postEvent(type, detail = "") {
  const response = await fetch(loopbackRequest(`${SERVER}/event`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-Extension-Id": EXTENSION_ID,
      "X-Tab-Title": encodeURIComponent(capturedTitle || "Pestaña de Chrome"),
    },
    body: JSON.stringify({ type, detail }),
  }));
  if (!response.ok) throw await responseError(response);
  return response;
}

function announce(state, title = capturedTitle, detail = "") {
  chrome.runtime.sendMessage({
    target: "service-worker",
    type: "CAPTURE_STATE",
    state,
    title,
    detail,
  }).catch(() => {});
}

function loopbackRequest(url, options = {}) {
  return new Request(url, {
    ...options,
    mode: "cors",
    targetAddressSpace: "loopback",
    signal: options.signal || AbortSignal.timeout(2500),
  });
}

async function responseError(response) {
  let detail = "";
  try {
    const payload = await response.json();
    detail = payload.error || "";
  } catch (_error) {
    // Keep the HTTP status when the server did not return JSON.
  }
  const error = new Error(detail ? `HTTP ${response.status}: ${detail}` : `HTTP ${response.status}`);
  error.status = response.status;
  return error;
}

async function sendFrame() {
  if (!stream || sendingFrame || video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) return;
  sendingFrame = true;
  const started = performance.now();
  try {
    const sourceWidth = video.videoWidth;
    const sourceHeight = video.videoHeight;
    if (!sourceWidth || !sourceHeight) return;
    const scale = Math.min(1, maxFrameWidth / sourceWidth);
    const width = Math.max(1, Math.round(sourceWidth * scale));
    const height = Math.max(1, Math.round(sourceHeight * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d", { alpha: false });
    context.drawImage(video, 0, 0, width, height);
    const blob = await canvasBlob(canvas);
    const encoded = performance.now();
    const response = await fetch(loopbackRequest(`${SERVER}/frame`, {
      method: "POST",
      headers: {
        "Content-Type": "image/jpeg",
        "X-Extension-Id": EXTENSION_ID,
        "X-Tab-Title": encodeURIComponent(capturedTitle || "Pestaña de Chrome"),
      },
      body: blob,
    }));
    if (response.status === 409) {
      await stopCapture("stopped", "Detenida desde el lector Python.");
      return;
    }
    if (!response.ok) throw await responseError(response);
    await response.arrayBuffer();
    sample = {encode_ms: Math.round(encoded - started),
              post_ms: Math.round(performance.now() - encoded)};
    lastServerSuccessAt = Date.now();
  } catch (error) {
    if ((error.status >= 400 && error.status < 500) || Date.now() - lastServerSuccessAt > 5000) {
      await stopCapture("error", `El receptor rechazó el frame: ${error.message}`);
    }
  } finally {
    sendingFrame = false;
  }
}

async function pollControl() {
  if (!stream) return;
  try {
    const response = await fetch(loopbackRequest(`${SERVER}/control`, {
      method: "POST",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-Extension-Id": EXTENSION_ID,
      },
      body: JSON.stringify(sample),
    }));
    if (!response.ok) throw await responseError(response);
    const control = await response.json();
    applyServerConfig(control);
    lastServerSuccessAt = Date.now();
    if (!control.enabled || control.stop) {
      await stopCapture("stopped", "Detenida desde el lector Python.");
    }
  } catch (error) {
    if ((error.status >= 400 && error.status < 500) || Date.now() - lastServerSuccessAt > 5000) {
      await stopCapture("error", `Se perdió o rechazó la conexión con el lector Python: ${error.message}`);
    }
  }
}

async function stopCapture(kind = "stopped", detail = "") {
  if (stopping || !stream) return;
  stopping = true;
  clearInterval(frameTimer);
  clearInterval(controlTimer);
  frameTimer = null;
  controlTimer = null;
  const oldTitle = capturedTitle;
  for (const track of stream.getTracks()) track.stop();
  stream = null;
  video.srcObject = null;
  capturedTabId = null;
  capturedTitle = oldTitle;
  let reportError = "";
  try {
    await postEvent(kind, detail);
  } catch (error) {
    reportError = `No se pudo informar al receptor: ${error.message}`;
  }
  announce(kind === "error" || reportError ? "error" : "stopped", oldTitle, detail || reportError);
  capturedTitle = "";
  stopping = false;
}

async function startCapture(message) {
  if (stream) await stopCapture("stopped", "Se reemplazó por otra pestaña.");
  stopping = false;
  capturedTabId = message.tabId;
  capturedTitle = message.title || "Pestaña de Chrome";
  lastServerSuccessAt = Date.now();
  try {
    const permission = await navigator.permissions.query({ name: "loopback-network" })
      .then((result) => result.state)
      .catch(() => "prompt");
    if (permission === "denied") {
      throw new Error("Chrome bloqueó el acceso a 127.0.0.1. Permite el acceso a red local/loopback para esta extensión en la configuración del sitio.");
    }
    stream = await navigator.mediaDevices.getUserMedia({
      audio: false,
      video: {
        mandatory: {
          chromeMediaSource: "tab",
          chromeMediaSourceId: message.streamId,
        },
      },
    });
    const controlResponse = await fetch(loopbackRequest(`${SERVER}/control`, {
      method: "POST",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-Extension-Id": EXTENSION_ID,
      },
      body: "{}",
    }));
    if (!controlResponse.ok) throw await responseError(controlResponse);
    const control = await controlResponse.json();
    applyServerConfig(control);
    if (!control.enabled || control.stop) {
      throw new Error("Inicia primero el receptor en la aplicación Python.");
    }
    lastServerSuccessAt = Date.now();
    video.srcObject = stream;
    await video.play();
    for (const track of stream.getVideoTracks()) {
      track.addEventListener("ended", () => {
        if (stream && !stopping) stopCapture("tab_closed", "La pestaña capturada se cerró o terminó el flujo.");
      }, { once: true });
    }
    await postEvent("started");
    announce("active");
    startFrameTimer();
    controlTimer = setInterval(pollControl, 1000);
    sendFrame();
  } catch (error) {
    const detail = error?.message || String(error);
    if (stream) {
      await stopCapture("error", detail);
    } else {
      let reportDetail = detail;
      try {
        await postEvent("error", detail);
      } catch (reportError) {
        reportDetail += `; el receptor tampoco aceptó el informe: ${reportError.message}`;
      }
      announce("error", capturedTitle, reportDetail);
      capturedTitle = "";
      capturedTabId = null;
      stopping = false;
    }
  }
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.target !== "offscreen") return;
  if (message.type === "START_CAPTURE") {
    startCapture(message);
    sendResponse({ accepted: true });
    return;
  }
  if (message.type === "STOP_CAPTURE") {
    stopCapture("stopped", "Detenida desde la extensión.");
    sendResponse({ accepted: true });
    return;
  }
  if (message.type === "TAB_REMOVED" && message.tabId === capturedTabId) {
    stopCapture("tab_closed", "La pestaña capturada se cerró.");
    sendResponse({ accepted: true });
    return;
  }
  sendResponse({ accepted: false });
});
