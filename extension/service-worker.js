const OFFSCREEN_PATH = "offscreen.html";

async function notifyOffscreen(message) {
  return chrome.runtime.sendMessage({ target: "offscreen", ...message });
}

async function ensureOffscreen() {
  const url = chrome.runtime.getURL(OFFSCREEN_PATH);
  const contexts = await chrome.runtime.getContexts({
    contextTypes: ["OFFSCREEN_DOCUMENT"],
    documentUrls: [url],
  });
  if (contexts.length === 0) {
    await chrome.offscreen.createDocument({
      url: OFFSCREEN_PATH,
      reasons: ["USER_MEDIA"],
      justification: "Consumir y transmitir el vídeo de la pestaña elegida por el usuario.",
    });
  }
}

async function setActionState(text, title) {
  await chrome.action.setBadgeText({ text });
  await chrome.action.setTitle({ title });
}

chrome.action.onClicked.addListener(async (tab) => {
  if (!tab.id) return;
  const title = tab.title || "Pestaña de Chrome";

  try {
    const captures = await chrome.tabCapture.getCapturedTabs();
    const activeCapture = captures.find((capture) => capture.status === "active");
    if (activeCapture) {
      await notifyOffscreen({ type: "STOP_CAPTURE", reason: "extension" });
      await setActionState("", "Captura detenida. Haz clic para capturar una pestaña.");
      return;
    }

    await ensureOffscreen();
    // This call is made as a direct result of the user's extension action.
    const streamId = await chrome.tabCapture.getMediaStreamId({ targetTabId: tab.id });
    await notifyOffscreen({
      type: "START_CAPTURE",
      streamId,
      tabId: tab.id,
      title,
    });
    await setActionState("REC", `Capturando: ${title}. Haz clic para detener.`);
  } catch (error) {
    const detail = error?.message || String(error);
    await setActionState("!", `No se pudo iniciar la captura: ${detail}`);
  }
});

chrome.tabs.onRemoved.addListener(async (tabId) => {
  try {
    await notifyOffscreen({ type: "TAB_REMOVED", tabId });
  } catch (_error) {
    // No offscreen document is open.
  }
});

chrome.runtime.onMessage.addListener((message) => {
  if (message?.target !== "service-worker") return;
  if (message.type === "CAPTURE_STATE") {
    if (message.state === "active") {
      setActionState("REC", `Capturando: ${message.title || "pestaña"}. Haz clic para detener.`);
    } else if (message.state === "error") {
      setActionState("!", message.detail || "No se pudo iniciar la captura.");
    } else {
      setActionState("", message.title || "Captura detenida.");
    }
  }
});
