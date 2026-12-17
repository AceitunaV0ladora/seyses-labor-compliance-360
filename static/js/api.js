/* Authenticated REST API client + Regional Perú formatters (PEN S/, DD/MM/AAAA) */
const API = {
  token: localStorage.getItem("seyses_token") || "",

  setToken(tok) {
    this.token = tok || "";
    if (tok) localStorage.setItem("seyses_token", tok);
    else localStorage.removeItem("seyses_token");
  },

  async request(path, options = {}) {
    const headers = Object.assign({}, options.headers || {});
    if (this.token) headers["Authorization"] = "Bearer " + this.token;
    if (options.body && !(options.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    const resp = await fetch(path, {
      method: options.method || "GET",
      headers,
      body: options.body && !(options.body instanceof FormData) && typeof options.body !== "string"
        ? JSON.stringify(options.body)
        : options.body,
    });
    const text = await resp.text();
    let data = {};
    try { data = text ? JSON.parse(text) : {}; } catch (_) { data = { raw: text }; }
    if (!resp.ok) {
      const err = new Error(data.error || `Error HTTP ${resp.status}`);
      err.status = resp.status;
      throw err;
    }
    return data;
  },

  get(path, params = {}) {
    const usp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== null && v !== undefined && v !== "") usp.set(k, v);
    });
    const qs = usp.toString();
    return this.request(qs ? `${path}?${qs}` : path);
  },

  post(path, body) { return this.request(path, { method: "POST", body }); },
  put(path, body) { return this.request(path, { method: "PUT", body }); },

  async download(path, params = {}, fallbackName = "export.xlsx") {
    const usp = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== null && v !== undefined && v !== "") usp.set(k, v);
    });
    const url = usp.toString() ? `${path}?${usp.toString()}` : path;
    const headers = {};
    if (this.token) headers["Authorization"] = "Bearer " + this.token;
    const resp = await fetch(url, { method: "GET", headers });
    if (!resp.ok) {
      let msg = `Error HTTP ${resp.status}`;
      try { const d = await resp.json(); if (d.error) msg = d.error; } catch (_) {}
      throw new Error(msg);
    }
    const cd = resp.headers.get("Content-Disposition") || "";
    const match = cd.match(/filename="?([^"]+)"?/i);
    const filename = match ? match[1] : fallbackName;
    const blob = await resp.blob();
    const objUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = objUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(objUrl), 2000);
    return filename;
  },
};

function fmtPEN(val) {
  if (val === null || val === undefined || val === "") return "—";
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  const sign = num < 0 ? "-" : "";
  return `${sign}S/ ${Math.abs(num).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

function fmtDatePE(iso) {
  if (!iso) return "—";
  const m = String(iso).match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return iso;
  return `${m[3]}/${m[2]}/${m[1]}`;
}

function esc(str) {
  if (str === null || str === undefined) return "";
  return String(str).replace(/[&<>"']/g, s => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[s]));
}

const CRITICALITY_HELP = {
  CRITICO: "CRÍTICO (Puntaje 16–25): Vulneración grave o afectación económica elevada/sistémica. Acción: Escalar inmediatamente a Statkraft y realizar seguimiento prioritario hasta acreditar la subsanación.",
  ALTO: "ALTO (Puntaje 10–15): Incumplimiento recurrente o con afectación colectiva/significativa. Acción: Notificar el incumplimiento, solicitar plan correctivo y realizar seguimiento prioritario.",
  MEDIO: "MODERADO (Puntaje 5–9): Incidencia ocasional con afectación económica individual o deficiencia puntual. Acción: Solicitar evidencia de subsanación y verificar su cumplimiento.",
  BAJO: "BAJO (Puntaje 1–4): Incidencia formal o diferencia menor aislada. Acción: Solicitar corrección ordinaria.",
};

function badgeCriticality(c) {
  const map = { CRITICO: "badge-red", ALTO: "badge-amber", MEDIO: "badge-blue", BAJO: "badge-gray" };
  const lbl = { CRITICO: "CRÍTICO", ALTO: "ALTO", MEDIO: "MODERADO", BAJO: "BAJO" };
  const tip = CRITICALITY_HELP[c] || "";
  return `<span class="badge ${map[c] || "badge-gray"}" title="${esc(tip)}" style="cursor:help;">${esc(lbl[c] || c)}</span>`;
}

function badgeStatus(st) {
  if (!st) return `<span class="badge badge-gray">—</span>`;
  const green = ["CONFORME", "CERRADO", "APROBADO", "APROBADA", "VERIFICADO", "ACTIVO", "VIGENTE"];
  const red = ["NO_CONFORME", "VENCIDO", "CRITICO", "RECHAZADA", "ESCALADO", "ESCALADA"];
  const amber = ["OBSERVADO", "SUBSANACION_PRESENTADA", "SUBSANADO_PARCIALMENTE", "APROBADA_PARCIAL", "NOTIFICADO", "EN_SUBSANACION", "CONFORME_CON_OBSERVACIONES_PERMITIDAS", "PENDIENTE_DECISION_CLIENTE"];
  const blue = ["EN_REVISION", "PRESENTADO", "EN_EVALUACION", "CONFIRMADO", "PENDIENTE_REEVALUACION", "BORRADOR", "HABILITADO", "SUBSANACION"];
  let cls = "badge-gray";
  if (green.includes(st)) cls = "badge-green";
  else if (red.includes(st)) cls = "badge-red";
  else if (amber.includes(st)) cls = "badge-amber";
  else if (blue.includes(st)) cls = "badge-blue";
  return `<span class="badge ${cls}">${esc(st.replace(/_/g, " "))}</span>`;
}

function showToast(msg, isError = false) {
  const c = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = "toast" + (isError ? " error" : "");
  el.textContent = msg;
  c.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}
