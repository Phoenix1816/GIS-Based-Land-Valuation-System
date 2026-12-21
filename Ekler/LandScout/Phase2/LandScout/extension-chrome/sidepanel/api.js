const store = globalThis.chrome?.storage?.local;

export const settings = {
  baseUrl: "http://127.0.0.1:8000",
  token: "",
  async load() {
    try {
      const v = await store.get(["backendUrl", "backendToken"]);
      if (v.backendUrl) this.baseUrl = v.backendUrl;
      if (v.backendToken) this.token = v.backendToken;
    } catch (_) { /* depolama yoksa varsayılanlar */ }
  },
  async save() {
    try { await store.set({ backendUrl: this.baseUrl, backendToken: this.token }); } catch (_) {}
  },
};

export class ApiError extends Error {
  constructor(status, code, message, details) { super(message); this.status = status; this.code = code; this.details = details; }
}

/** JSON veya FormData ile istek atar; hata gövdesini {error:{code,message,details}} olarak ApiError'a çevirir. */
export async function request(method, path, { json, form } = {}) {
  const headers = {};
  if (settings.token) headers["X-LandScout-Token"] = settings.token;
  let body;
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  else if (form) body = form;
  let res;
  try {
    res = await fetch(settings.baseUrl.replace(/\/$/, "") + path, { method, headers, body });
  } catch (e) {
    throw new ApiError(0, "NETWORK", "Backend'e ulaşılamadı. start-backend.bat çalışıyor mu?");
  }
  let data = null;
  try { data = await res.json(); } catch (_) { /* gövde yok */ }
  if (!res.ok) {
    const err = data?.error;
    throw new ApiError(res.status, err?.code ?? `HTTP_${res.status}`, err?.message ?? data?.detail ?? `HTTP ${res.status}`, err?.details);
  }
  return data;
}
