// Lightweight same-origin HTTP & ComfyUI WebSocket client for Studio v4.0

export const CLIENT_ID = "aistudio_" + Math.random().toString(36).slice(2, 10);

// In-memory preview URL cache keyed by ComfyUI relative filename (excluded from undo snapshots)
export const previewUrlCache = new Map();

export async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) {
    const txt = await res.text();
    let msg = txt.slice(0, 260);
    try {
      const parsed = JSON.parse(txt);
      if (parsed && parsed.error) msg = parsed.error;
    } catch (_) {}
    throw new Error(`HTTP ${res.status}: ${msg}`);
  }
  return res.json();
}

export function refPreviewUrl(filename) {
  if (!filename) return "";
  if (previewUrlCache.has(filename)) return previewUrlCache.get(filename);
  const parts = String(filename).replace(/\\/g, "/").split("/");
  const base = parts.pop();
  const sub = parts.join("/");
  return `/view?filename=${encodeURIComponent(base)}&subfolder=${encodeURIComponent(sub)}&type=input`;
}

export function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result || ""));
    r.onerror = () => reject(new Error("读取图片文件失败"));
    r.readAsDataURL(file);
  });
}

export function connectComfyWS({ previewMode, onProgress, onExecuting }) {
  if (previewMode) return;
  try {
    const proto = location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${location.host}/ws?clientId=${encodeURIComponent(CLIENT_ID)}`);
    ws.onmessage = (ev) => {
      if (typeof ev.data !== "string") return;
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "progress" && msg.data && msg.data.max) {
          onProgress?.(msg.data.value, msg.data.max);
        } else if (msg.type === "executing" && msg.data && msg.data.node) {
          onExecuting?.(String(msg.data.node));
        }
      } catch (_) {}
    };
    ws.onclose = () => setTimeout(() => connectComfyWS({ previewMode, onProgress, onExecuting }), 4000);
  } catch (_) {}
}
