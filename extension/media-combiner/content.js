(() => {
  if (window.__mediaCombinerLoaded) return;
  window.__mediaCombinerLoaded = true;

  let pickerActive = false;
  let hoveredElement = null;
  let highlight = null;

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    if (message?.type === "MC_START_PICK") {
      startPicker();
      sendResponse({ ok: true });
      return false;
    }
    if (message?.type === "MC_SCAN_PAGE") {
      const candidates = collectFromPage();
      saveCandidates(candidates);
      showPanel(candidates, 24, 24, "Page media");
      sendResponse({ ok: true, count: candidates.length });
      return false;
    }
    return false;
  });

  function startPicker() {
    if (pickerActive) return;
    pickerActive = true;
    document.documentElement.style.cursor = "crosshair";
    highlight = document.createElement("div");
    highlight.className = "mc-picker-highlight";
    document.documentElement.appendChild(highlight);

    window.addEventListener("mousemove", onPickerMove, true);
    window.addEventListener("click", onPickerClick, true);
    window.addEventListener("keydown", onPickerKeydown, true);
  }

  function stopPicker() {
    pickerActive = false;
    hoveredElement = null;
    document.documentElement.style.cursor = "";
    highlight?.remove();
    highlight = null;
    window.removeEventListener("mousemove", onPickerMove, true);
    window.removeEventListener("click", onPickerClick, true);
    window.removeEventListener("keydown", onPickerKeydown, true);
  }

  function onPickerMove(event) {
    hoveredElement = event.target;
    const rect = hoveredElement.getBoundingClientRect();
    Object.assign(highlight.style, {
      left: `${Math.max(0, rect.left)}px`,
      top: `${Math.max(0, rect.top)}px`,
      width: `${Math.max(1, rect.width)}px`,
      height: `${Math.max(1, rect.height)}px`
    });
  }

  function onPickerClick(event) {
    event.preventDefault();
    event.stopPropagation();
    const target = hoveredElement || event.target;
    const candidates = collectFromPoint(target, event.clientX, event.clientY);
    stopPicker();
    saveCandidates(candidates);
    showPanel(candidates, event.clientX, event.clientY, "Element media");
  }

  function onPickerKeydown(event) {
    if (event.key === "Escape") stopPicker();
  }

  function collectFromPage() {
    const candidates = [];
    document.querySelectorAll("img, video, audio, source, a[href], link[href], meta[content]").forEach((element) => {
      collectDirect(element, candidates);
    });
    document.querySelectorAll("[style]").forEach((element) => {
      collectStyleUrls(element.getAttribute("style") || "", candidates, "style");
    });
    collectLiteralUrls(document.documentElement.innerHTML, candidates);
    return filterRelevant(dedupe(candidates));
  }

  function collectFromPoint(target, x, y) {
    const stack = document.elementsFromPoint(x, y).filter((element) => element !== highlight);
    return collectFromElements([target, ...stack]);
  }

  function collectFromElement(element) {
    return collectFromElements([element]);
  }

  function collectFromElements(elements) {
    const candidates = [];
    const related = [];
    elements.filter(Boolean).forEach((element) => collectRelatedElements(element, related));
    related.forEach((item) => collectDirect(item, candidates));
    elements.filter(Boolean).forEach((element) => collectAncestorStyles(element, candidates));

    return filterRelevant(dedupe(candidates));
  }

  function collectRelatedElements(element, related) {
    addElement(element, related);
    const link = element.closest?.("a[href]");
    addElement(link, related);

    element.querySelectorAll?.("img, picture, video, audio, source, a[href]").forEach((child) => addElement(child, related));

    let current = element;
    for (let depth = 0; current && depth < 7; depth += 1, current = current.parentElement) {
      if (current === document.body || current === document.documentElement) break;
      addElement(current, related);
      if (isReasonableContainer(current)) {
        current.querySelectorAll?.("img, picture, video, audio, source").forEach((child) => addElement(child, related));
      }
      const closestLink = current.closest?.("a[href]");
      addElement(closestLink, related);
    }
  }

  function collectAncestorStyles(element, candidates) {
    let current = element;
    for (let depth = 0; current && depth < 7; depth += 1, current = current.parentElement) {
      const style = getComputedStyle(current);
      collectStyleUrls(style.backgroundImage || "", candidates, "computed-style");
    }
  }

  function addElement(element, related) {
    if (!element || related.includes(element)) return;
    related.push(element);
  }

  function isReasonableContainer(element) {
    if (element.matches?.("article, figure, picture, [role='article'], [data-testid*='media' i]")) {
      return true;
    }
    const rect = element.getBoundingClientRect();
    const area = rect.width * rect.height;
    const viewportArea = window.innerWidth * window.innerHeight;
    return area > 0 && area < viewportArea * 0.7;
  }

  function collectDirect(element, candidates) {
    const tag = element.tagName?.toLowerCase();
    addUrl(element.currentSrc, candidates, "auto", tag, "currentSrc");
    addUrl(element.src, candidates, "auto", tag, "src");
    addUrl(element.href, candidates, "auto", tag, "href");
    addUrl(element.poster, candidates, "image", tag, "poster");
    addUrl(element.content, candidates, classifyMeta(element), tag, "content");
    parseSrcset(element.srcset || element.getAttribute?.("srcset") || "").forEach((url) => {
      addUrl(url, candidates, "auto", tag, "srcset");
    });
  }

  function addUrl(value, candidates, kind = "asset", tag = "", attribute = "") {
    const url = normalizeUrl(value);
    if (!url) return;
    if (kind === "auto") kind = classifyCandidate(url, tag, attribute);
    candidates.push({ url, kind, tag, attribute });
  }

  function normalizeUrl(value) {
    if (!value || typeof value !== "string") return "";
    const cleaned = value.trim().replaceAll("\\/", "/").replace(/^['"]|['"]$/g, "");
    if (!cleaned || cleaned.startsWith("data:") || cleaned.startsWith("javascript:")) return "";
    try {
      const url = new URL(cleaned, document.baseURI);
      if (!["http:", "https:", "blob:"].includes(url.protocol)) return "";
      return url.href;
    } catch {
      return "";
    }
  }

  function parseSrcset(value) {
    return value
      .split(",")
      .map((item) => item.trim().split(/\s+/)[0])
      .filter(Boolean);
  }

  function collectStyleUrls(value, candidates, attribute) {
    if (!candidates) return;
    for (const match of value.matchAll(/url\((['"]?)(.*?)\1\)/g)) {
      addUrl(match[2], candidates, "image", "style", attribute);
    }
  }

  function collectLiteralUrls(value, candidates) {
    const text = (value || "").replaceAll("\\/", "/");
    for (const match of text.matchAll(/https?:\/\/[^'"<>\s)]+/gi)) {
      addUrl(match[0], candidates, classifyByExtension(match[0]), "literal", "html");
    }
  }

  function classifyCandidate(url, tag, attribute) {
    const byExtension = classifyByExtension(url);
    if (byExtension !== "asset") return byExtension;
    if (tag === "img" || attribute === "poster") return "image";
    if (tag === "audio") return "audio";
    if (tag === "video") return "video";
    if (tag === "source") return "media";
    return "asset";
  }

  function classifyMeta(element) {
    const name = `${element.getAttribute?.("property") || ""} ${element.getAttribute?.("name") || ""}`.toLowerCase();
    if (name.includes("image")) return "image";
    if (name.includes("audio")) return "audio";
    if (name.includes("video")) return "video";
    return "asset";
  }

  function classifyByExtension(url) {
    const path = new URL(url).pathname.toLowerCase();
    if (/\.(avif|gif|jpe?g|png|svg|webp)$/.test(path)) return "image";
    if (/\.(aac|flac|m3u8|m4a|mp3|oga|ogg|opus|wav)$/.test(path)) return "audio";
    if (/\.(m4v|mov|mp4|mpeg|mpg|webm)$/.test(path)) return "video";
    return "asset";
  }

  function dedupe(candidates) {
    const seen = new Set();
    return candidates.filter((candidate) => {
      const key = `${candidate.kind}\n${candidate.url}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }

  function filterRelevant(candidates) {
    const media = candidates.filter((candidate) => candidate.kind !== "asset");
    if (media.length) return sortCandidates(media);
    return sortCandidates(candidates.slice(0, 20));
  }

  function sortCandidates(candidates) {
    const rank = { image: 0, video: 1, audio: 2, playlist: 3, media: 4, asset: 5 };
    return [...candidates].sort((a, b) => {
      const kindDelta = (rank[a.kind] ?? 9) - (rank[b.kind] ?? 9);
      if (kindDelta) return kindDelta;
      return scoreUrl(b.url) - scoreUrl(a.url);
    });
  }

  function scoreUrl(url) {
    let score = 0;
    if (/cdn|scontent|fastly|akamai|cloudfront|googlevideo|ytimg/i.test(url)) score += 10;
    if (/[?&](w|width|s|size|quality)=/i.test(url)) score += 2;
    if (/\.(avif|webp|jpe?g|png|mp4|webm|m4a|mp3|opus)(\?|$)/i.test(url)) score += 5;
    if (/\/avatar|\/sprite|\/rsrc\.php/i.test(url)) score -= 6;
    return score;
  }

  function showPanel(candidates, x, y, title) {
    document.querySelector(".mc-panel")?.remove();
    const panel = document.createElement("div");
    panel.className = "mc-panel";
    panel.style.left = `${Math.min(x, window.innerWidth - 640)}px`;
    panel.style.top = `${Math.min(y, window.innerHeight - 540)}px`;

    const header = document.createElement("div");
    header.className = "mc-panel__header";
    header.innerHTML = `<div class="mc-panel__title">${escapeHtml(title)} (${candidates.length})</div>`;
    const close = document.createElement("button");
    close.className = "mc-panel__close";
    close.textContent = "Close";
    close.addEventListener("click", () => panel.remove());
    header.appendChild(close);
    panel.appendChild(header);
    makeDraggable(panel, header);

    if (!candidates.length) {
      const empty = document.createElement("div");
      empty.className = "mc-panel__empty";
      empty.textContent = "No media URLs found on this element.";
      panel.appendChild(empty);
    }

    candidates.forEach((candidate) => {
      const row = document.createElement("div");
      row.className = "mc-candidate";
      row.innerHTML = `
        <div class="mc-candidate__kind">${escapeHtml(candidate.kind)}</div>
        <div>
          <div class="mc-candidate__url">${escapeHtml(candidate.url)}</div>
          <div class="mc-candidate__actions"></div>
        </div>
      `;
      const actions = row.querySelector(".mc-candidate__actions");
      actions.appendChild(button("Download", () => download(candidate.url)));
      actions.appendChild(button("Copy URL", () => copyText(candidate.url)));
      actions.appendChild(button("Copy CLI", () => copyText(`media-combiner download "${candidate.url}" -o raw`)));
      panel.appendChild(row);
    });

    document.documentElement.appendChild(panel);
  }

  function button(label, action) {
    const element = document.createElement("button");
    element.textContent = label;
    element.addEventListener("click", action);
    return element;
  }

  function makeDraggable(panel, handle) {
    let startX = 0;
    let startY = 0;
    let startLeft = 0;
    let startTop = 0;
    let dragging = false;

    handle.addEventListener("mousedown", (event) => {
      if (event.target.closest("button")) return;
      dragging = true;
      startX = event.clientX;
      startY = event.clientY;
      startLeft = panel.offsetLeft;
      startTop = panel.offsetTop;
      event.preventDefault();
    });

    window.addEventListener("mousemove", (event) => {
      if (!dragging) return;
      const left = Math.max(0, Math.min(window.innerWidth - 80, startLeft + event.clientX - startX));
      const top = Math.max(0, Math.min(window.innerHeight - 40, startTop + event.clientY - startY));
      panel.style.left = `${left}px`;
      panel.style.top = `${top}px`;
    });

    window.addEventListener("mouseup", () => {
      dragging = false;
    });
  }

  function download(url) {
    chrome.runtime.sendMessage({ type: "MC_DOWNLOAD_URL", url }, (response) => {
      if (!response?.ok) copyText(url);
    });
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      window.prompt("Copy:", text);
    }
  }

  function saveCandidates(candidates) {
    chrome.runtime.sendMessage({ type: "MC_SAVE_CANDIDATES", candidates });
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
})();
