/* Main SPA Controller, RBAC Navigation, Global Filters, Login + MFA & Notifications */
const DEMO_USERS = [
  { label: "Superadmin SEYSES (MFA)", email: "admin@seyses.pe", pass: "Seyses2027!", tag: "Control Total" },
  { label: "Auditor Laboral SEYSES (MFA)", email: "auditor@seyses.pe", pass: "Seyses2027!", tag: "Auditoría & Cruces" },
  { label: "Cliente: Statkraft Perú", email: "ejecutivo@statkraft.pe", pass: "Statkraft2027!", tag: "Dashboard Ejecutivo" },
  { label: "Contratista: Alfa", email: "admin@alfa.pe", pass: "Contratista2027!", tag: "FICTICIO-1 · Ene–Abr" },
  { label: "Contratista: Beta", email: "admin@beta.pe", pass: "Contratista2027!", tag: "FICTICIO-2 · Ene–Abr" },
  { label: "Contratista: Gamma", email: "admin@gamma.pe", pass: "Contratista2027!", tag: "FICTICIO-3 · Ene–Abr" },
];

/* Official SEYSES Brandbook 2024 Thin-Line SVG Iconography (Pages 30-31) */
const SEYSES_ICONS = {
  chart: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="3" y="3" width="18" height="18"/><line x1="8" y1="16" x2="8" y2="11"/><line x1="12" y1="16" x2="12" y2="7"/><line x1="16" y1="16" x2="16" y2="13"/></svg>`,
  energy: `<svg class="seyses-icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8"/><polyline points="13 7 9 13 13 13 11 17"/></svg>`,
  building: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18"/><line x1="9" y1="8" x2="11" y2="8"/><line x1="13" y1="8" x2="15" y2="8"/><line x1="9" y1="12" x2="11" y2="12"/><line x1="13" y1="12" x2="15" y2="12"/><path d="M10 21v-4h4v4"/></svg>`,
  grid: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg>`,
  doc: `<svg class="seyses-icon" viewBox="0 0 24 24"><path d="M14 2H6v20h12V8z"/><polyline points="14 2 14 8 18 8"/><line x1="9" y1="13" x2="15" y2="13"/><line x1="9" y1="17" x2="13" y2="17"/></svg>`,
  checklist: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18"/><polyline points="8 9 10 11 13 8"/><line x1="8" y1="15" x2="16" y2="15"/></svg>`,
  calc: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="4" y="2" width="16" height="20"/><line x1="8" y1="6" x2="16" y2="6"/><line x1="8" y1="11" x2="10" y2="11"/><line x1="14" y1="11" x2="16" y2="11"/><line x1="8" y1="15" x2="10" y2="15"/><line x1="14" y1="15" x2="16" y2="15"/></svg>`,
  scale: `<svg class="seyses-icon" viewBox="0 0 24 24"><line x1="12" y1="3" x2="12" y2="21"/><line x1="4" y1="7" x2="20" y2="7"/><path d="M4 7l3 7H1z"/><path d="M20 7l3 7h-6z"/><line x1="8" y1="21" x2="16" y2="21"/></svg>`,
  link: `<svg class="seyses-icon" viewBox="0 0 24 24"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>`,
  alert: `<svg class="seyses-icon" viewBox="0 0 24 24"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`,
  currency: `<svg class="seyses-icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M15 9.5c0-1.4-1.3-2.5-3-2.5s-3 1.1-3 2.5 1.3 2 3 2.5 3 1.1 3 2.5-1.3 2.5-3 2.5-3-1.1-3-2.5"/><line x1="12" y1="5" x2="12" y2="7"/><line x1="12" y1="17" x2="12" y2="19"/></svg>`,
  checkCircle: `<svg class="seyses-icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><polyline points="8.5 12.5 11 15 16 9.5"/></svg>`,
  award: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="12"/><circle cx="12" cy="10" r="3"/><polyline points="10 16 9 22 12 20 15 22 14 16"/></svg>`,
  report: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="4" y="3" width="16" height="18"/><line x1="8" y1="8" x2="16" y2="8"/><line x1="8" y1="12" x2="16" y2="12"/><line x1="8" y1="16" x2="12" y2="16"/></svg>`,
  globe: `<svg class="seyses-icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><line x1="3" y1="12" x2="21" y2="12"/><path d="M12 3a14 14 0 0 1 0 18 14 14 0 0 1 0-18z"/></svg>`,
  solar: `<svg class="seyses-icon" viewBox="0 0 24 24"><polygon points="4 14 7 6 17 6 20 14"/><line x1="12" y1="6" x2="12" y2="14"/><line x1="5.5" y1="10" x2="18.5" y2="10"/><line x1="12" y1="14" x2="12" y2="20"/><line x1="8" y1="20" x2="16" y2="20"/></svg>`,
  users: `<svg class="seyses-icon" viewBox="0 0 24 24"><circle cx="9" cy="7" r="3"/><path d="M3 20v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2"/><circle cx="17" cy="8" r="2.5"/><path d="M21 20v-1.5a3 3 0 0 0-2.5-3"/></svg>`,
  calendar: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="17"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="16" y1="2" x2="16" y2="6"/></svg>`,
  leaf: `<svg class="seyses-icon" viewBox="0 0 24 24"><path d="M19 5c-7 0-13 4-13 12 0 1.5.5 2 2 2 8 0 12-6 12-13z"/><line x1="6" y1="19" x2="14" y2="11"/></svg>`,
  shield: `<svg class="seyses-icon" viewBox="0 0 24 24"><path d="M12 2L4 5v6c0 5 3.5 9.5 8 11 4.5-1.5 8-6 8-11V5z"/><polyline points="9 12 11 14 15 10"/></svg>`,
  mail: `<svg class="seyses-icon" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14"/><polyline points="3 7 12 13 21 7"/></svg>`,
};

const NAV_MENU = [
  { section: "Dashboards y Matriz", items: [
    { id: "executive", label: "Dashboard Ejecutivo", icon: SEYSES_ICONS.chart, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CLIENT_VIEWER"] },
    { id: "seyses_operative", label: "Dashboard SEYSES", icon: SEYSES_ICONS.energy, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR"] },
    { id: "contractor_portal", label: "Portal Contratista (17 Req.)", icon: SEYSES_ICONS.building, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER"] },
    { id: "consolidated_matrix", label: "Matriz Consolidada 17", icon: SEYSES_ICONS.grid, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CLIENT_VIEWER"] },
  ]},
  { section: "Auditoría Laboral", items: [
    { id: "documents", label: "Gestión Documental & OCR", icon: SEYSES_ICONS.doc, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER"] },
    { id: "validation_matrix", label: "Cumplimiento Laboral (30)", icon: SEYSES_ICONS.checklist, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CLIENT_VIEWER"] },
    { id: "payroll_audit", label: "Auditoría Nómina (19 cols)", icon: SEYSES_ICONS.calc, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CLIENT_VIEWER"] },
    { id: "liquidations", label: "Liquidaciones (REQ-15)", icon: SEYSES_ICONS.scale, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN"] },
    { id: "cross_checks", label: "Cruce Información (19)", icon: SEYSES_ICONS.link, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR"] },
  ]},
  { section: "Riesgos y Acreditación", items: [
    { id: "findings", label: "Observaciones y Hallazgos", icon: SEYSES_ICONS.alert, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER", "CLIENT_VIEWER"] },
    { id: "contingencies", label: "Contingencias Económicas", icon: SEYSES_ICONS.currency, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CLIENT_VIEWER"] },
    { id: "remediations", label: "Subsanaciones", icon: SEYSES_ICONS.checkCircle, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER", "CLIENT_VIEWER"] },
    { id: "accreditation", label: "Acreditación Laboral", icon: SEYSES_ICONS.award, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CLIENT_VIEWER"] },
    { id: "email_alerts", label: "Alertas y Correos", icon: SEYSES_ICONS.mail, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CLIENT_VIEWER"] },
    { id: "reports", label: "Informes (PDF / Excel)", icon: SEYSES_ICONS.report, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CLIENT_VIEWER"] },
  ]},
  { section: "Administración y Seguridad", items: [
    { id: "clients_projects", label: "Clientes y Proyectos", icon: SEYSES_ICONS.solar, roles: ["SUPERADMIN", "COORDINATOR", "CLIENT_VIEWER"] },
    { id: "contractors", label: "Contratistas y Subcontr.", icon: SEYSES_ICONS.globe, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CLIENT_VIEWER"] },
    { id: "workers", label: "Trabajadores", icon: SEYSES_ICONS.users, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER", "CLIENT_VIEWER"] },
    { id: "periods", label: "Periodos Supervisión", icon: SEYSES_ICONS.calendar, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN"] },
    { id: "normative", label: "Configuración Normativa", icon: SEYSES_ICONS.leaf, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR"] },
    { id: "security", label: "Seguridad y Trazabilidad", icon: SEYSES_ICONS.shield, roles: ["SUPERADMIN", "COORDINATOR", "AUDITOR"] },
  ]},
];

const App = {
  user: null,
  currentView: "executive",
  viewParams: {},
  searchTerm: "",
  unmaskPii: false,
  preMfaToken: null,

  async init() {
    this.setupTheme();
    this.setupLoginUI();
    this.setupShellEvents();

    if (API.token) {
      try {
        const res = await API.get("/api/auth/me");
        this.user = res.user;
        await this.enterApp();
        return;
      } catch (_) {
        API.setToken("");
      }
    }
    this.showLogin();
  },

  setupTheme() {
    const saved = localStorage.getItem("seyses_theme") || "light";
    document.documentElement.setAttribute("data-theme", saved);
    document.getElementById("theme-toggle-btn").onclick = () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("seyses_theme", next);
    };
  },

  setupLoginUI() {
    const grid = document.getElementById("demo-quick-buttons");
    grid.innerHTML = DEMO_USERS.map((u, idx) => `
      <button type="button" class="demo-btn" data-idx="${idx}">
        <strong>${esc(u.label)}</strong>
        <span>${esc(u.email)} · ${esc(u.tag)}</span>
      </button>`).join("");
    grid.querySelectorAll(".demo-btn").forEach(btn => {
      btn.onclick = () => {
        const u = DEMO_USERS[Number(btn.dataset.idx)];
        document.getElementById("login-email").value = u.email;
        document.getElementById("login-password").value = u.pass;
        document.getElementById("mfa-box").classList.add("hidden");
        document.getElementById("login-mfa").value = "";
        this.preMfaToken = null;
        document.getElementById("login-form").requestSubmit();
      };
    });

    document.getElementById("login-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const errBox = document.getElementById("login-error");
      errBox.classList.add("hidden");
      const email = document.getElementById("login-email").value.trim();
      const password = document.getElementById("login-password").value;
      const mfaCode = document.getElementById("login-mfa").value.trim();

      try {
        if (this.preMfaToken && mfaCode) {
          const res = await API.post("/api/auth/mfa/verify", { pre_mfa_token: this.preMfaToken, mfa_code: mfaCode });
          API.setToken(res.token);
          this.user = res.user;
          this.preMfaToken = null;
          await this.enterApp();
          return;
        }
        const res = await API.post("/api/auth/login", { email, password, mfa_code: mfaCode || undefined });
        if (res.mfa_required) {
          this.preMfaToken = res.pre_mfa_token;
          document.getElementById("mfa-box").classList.remove("hidden");
          document.getElementById("mfa-demo-hint").textContent = `Código TOTP activo (modo demo): ${res.demo_totp_code}`;
          document.getElementById("login-mfa").value = res.demo_totp_code;
          document.getElementById("login-submit-btn").textContent = "Verificar Código MFA e Ingresar";
          return;
        }
        API.setToken(res.token);
        this.user = res.user;
        await this.enterApp();
      } catch (e) {
        errBox.textContent = e.message;
        errBox.classList.remove("hidden");
      }
    };
  },

  setupShellEvents() {
    document.getElementById("logout-btn").onclick = async () => {
      try { await API.post("/api/auth/logout", {}); } catch (_) {}
      API.setToken("");
      this.user = null;
      this.showLogin();
    };
    ["filter-client", "filter-project", "filter-contractor", "filter-period"].forEach(id => {
      document.getElementById(id).onchange = () => this.refresh();
    });
    document.getElementById("global-search").oninput = (ev) => {
      this.searchTerm = ev.target.value.trim();
      if (this.currentView === "workers") this.refresh();
    };
    document.getElementById("drawer-close-btn").onclick = () => this.closeDrawer();
    document.getElementById("drawer-backdrop").onclick = () => this.closeDrawer();
    document.getElementById("modal-close-btn").onclick = () => this.closeModal();
    document.getElementById("notif-toggle-btn").onclick = () => this.openNotificationsDrawer();
    document.getElementById("toggle-sidebar-btn").onclick = () => document.getElementById("sidebar").classList.toggle("open");
    const excelBtn = document.getElementById("topbar-excel-sync-btn");
    if (excelBtn) excelBtn.onclick = () => ViewsAdmin.openReloadAuditExcelModal();
    const exportBtn = document.getElementById("topbar-excel-export-btn");
    if (exportBtn) exportBtn.onclick = () => this.downloadScopedExcel();
  },

  async downloadScopedExcel(allPeriods = false) {
    try {
      const f = this.getFilters();
      if (allPeriods) delete f.period_code;
      showToast("Generando archivo Excel (.xlsx) según tu alcance...");
      const fname = await API.download("/api/audit-excel/export", f, "Auditoria_Laboral_2027.xlsx");
      showToast(`Excel descargado: ${fname}`);
    } catch (e) {
      showToast(e.message || "Error al exportar Excel.", true);
    }
  },

  showLogin() {
    document.getElementById("login-screen").classList.remove("hidden");
    document.getElementById("app-shell").classList.add("hidden");
    document.getElementById("login-submit-btn").textContent = "Ingresar a la Plataforma";
    document.getElementById("mfa-box").classList.add("hidden");
  },

  async enterApp() {
    document.getElementById("login-screen").classList.add("hidden");
    document.getElementById("app-shell").classList.remove("hidden");
    document.getElementById("user-name-label").textContent = this.user.full_name;
    document.getElementById("user-role-label").textContent = this.user.role_label;

    const excelBtn = document.getElementById("topbar-excel-sync-btn");
    if (excelBtn) {
      const canSyncExcel = ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN"].includes(this.user.role);
      excelBtn.classList.toggle("hidden", !canSyncExcel);
    }

    this.renderSidebar();
    await this.loadGlobalFilters();
    await this.loadNotificationsBadge();

    const defaultView = ["CONTRACTOR_ADMIN", "CONTRACTOR_USER"].includes(this.user.role)
      ? "contractor_portal"
      : (this.user.role === "AUDITOR" ? "seyses_operative" : "executive");
    this.navigate(defaultView);
  },

  renderSidebar() {
    const nav = document.getElementById("sidebar-nav");
    nav.innerHTML = NAV_MENU.map(group => {
      const visible = group.items.filter(it => it.roles.includes(this.user.role));
      if (!visible.length) return "";
      return `<div class="nav-section">${esc(group.section)}</div>` + visible.map(it => `
        <button class="nav-item" data-view="${it.id}"><span>${it.icon}</span><span>${esc(it.label)}</span></button>
      `).join("");
    }).join("");
    nav.querySelectorAll(".nav-item").forEach(btn => {
      btn.onclick = () => {
        document.getElementById("sidebar").classList.remove("open");
        this.navigate(btn.dataset.view);
      };
    });
  },

  async loadGlobalFilters() {
    const [clRes, prRes, ctRes, perRes] = await Promise.all([
      API.get("/api/clients"),
      API.get("/api/projects"),
      API.get("/api/contractors"),
      API.get("/api/periods"),
    ]);
    const isContractor = ["CONTRACTOR_ADMIN", "CONTRACTOR_USER"].includes(this.user.role);

    const clSel = document.getElementById("filter-client");
    clSel.innerHTML = (clRes.clients.length > 1 ? `<option value="">Todos los Clientes</option>` : "") +
      clRes.clients.map(c => `<option value="${c.id}">${esc(c.trade_name || c.business_name)}</option>`).join("");

    const prSel = document.getElementById("filter-project");
    prSel.innerHTML = `<option value="">Todos los Proyectos</option>` +
      prRes.projects.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("");

    const ctSel = document.getElementById("filter-contractor");
    ctSel.innerHTML = (isContractor ? "" : `<option value="">Todas las Contratistas</option>`) +
      ctRes.contractors.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("");
    ctSel.disabled = isContractor;

    const pSel = document.getElementById("filter-period");
    const prevVal = pSel.value;
    const uniquePeriods = [...new Set((perRes.periods || []).map(p => p.period_code))].sort().reverse();
    if (uniquePeriods.length) {
      const monthNames = { "01": "Enero", "02": "Febrero", "03": "Marzo", "04": "Abril", "05": "Mayo", "06": "Junio", "07": "Julio", "08": "Agosto", "09": "Septiembre", "10": "Octubre", "11": "Noviembre", "12": "Diciembre" };
      const fmtP = (code) => {
        const [y, m] = code.split("-");
        return `${monthNames[m] || m} ${y} (${code})`;
      };
      pSel.innerHTML = `<option value="">Todos los Periodos</option>` +
        uniquePeriods.map(code => `<option value="${esc(code)}">${esc(fmtP(code))}</option>`).join("");
      pSel.value = uniquePeriods.includes(prevVal) ? prevVal : uniquePeriods[0];
    }
  },

  getFilters() {
    return {
      client_id: document.getElementById("filter-client").value,
      project_id: document.getElementById("filter-project").value,
      contractor_id: document.getElementById("filter-contractor").value,
      period_code: document.getElementById("filter-period").value,
    };
  },

  setContractorFilter(cid) {
    const sel = document.getElementById("filter-contractor");
    if (!sel.disabled) {
      sel.value = cid;
      this.refresh();
    }
  },

  async loadNotificationsBadge() {
    try {
      const res = await API.get("/api/notifications");
      const badge = document.getElementById("notif-badge");
      if (res.unread > 0) {
        badge.textContent = res.unread;
        badge.classList.remove("hidden");
      } else badge.classList.add("hidden");
    } catch (_) {}
  },

  async openNotificationsDrawer() {
    const res = await API.get("/api/notifications");
    this.openDrawer(`Centro de Notificaciones (${res.unread} sin leer)`, res.notifications.length
      ? res.notifications.map(n => `
        <div class="card" style="padding:11px;border-left:4px solid ${n.severity === "CRITICAL" ? "var(--red)" : n.severity === "WARNING" ? "var(--amber)" : "var(--teal)"};">
          <div style="display:flex;justify-content:space-between;align-items:center;">
            <strong>${esc(n.title)}</strong>
            ${!n.is_read ? `<button class="btn btn-outline btn-sm" onclick="App.markNotifRead('${n.id}')">Marcar leída</button>` : '<span class="muted">Leída</span>'}
          </div>
          <div style="font-size:12.5px;margin-top:4px;">${esc(n.message)}</div>
          <div class="muted" style="font-size:11px;margin-top:4px;">${fmtDatePE(n.created_at)}</div>
        </div>`).join("")
      : '<p class="muted">Sin notificaciones recientes.</p>');
  },

  async markNotifRead(nid) {
    await API.put(`/api/notifications/${nid}/read`, {});
    await this.loadNotificationsBadge();
    await this.openNotificationsDrawer();
  },

  async navigate(viewId, params = {}) {
    this.currentView = viewId;
    this.viewParams = params;
    document.querySelectorAll(".nav-item").forEach(b => b.classList.toggle("active", b.dataset.view === viewId));
    await this.refresh();
  },

  async refresh() {
    const el = document.getElementById("main-content");
    el.innerHTML = `<div class="muted" style="padding:24px;">Actualizando información desde la base de datos...</div>`;
    const handlers = {
      executive: ViewsDashboards.executive,
      seyses_operative: ViewsDashboards.seysesOperative,
      contractor_portal: ViewsDashboards.contractorPortal,
      consolidated_matrix: ViewsDashboards.consolidatedMatrix,
      documents: ViewsAdmin.documents,
      validation_matrix: ViewsAdmin.validationMatrix,
      payroll_audit: ViewsAudit.payrollAudit,
      liquidations: ViewsAudit.liquidations,
      cross_checks: ViewsAudit.crossChecks,
      findings: ViewsAudit.findings,
      contingencies: ViewsAudit.contingencies,
      remediations: ViewsAudit.remediations,
      accreditation: ViewsAdmin.accreditation,
      email_alerts: ViewsAdmin.emailAlerts,
      reports: ViewsAdmin.reports,
      clients_projects: ViewsAdmin.clientsProjects,
      contractors: ViewsAdmin.contractors,
      workers: ViewsAdmin.workers,
      periods: ViewsAdmin.periods,
      normative: ViewsAdmin.normative,
      security: ViewsAdmin.securityAudit,
    };
    try {
      await (handlers[this.currentView] || ViewsDashboards.executive)(el);
    } catch (e) {
      el.innerHTML = `<div class="alert-error">Error al cargar módulo: ${esc(e.message)}</div>`;
    }
  },

  openDrawer(title, html) {
    document.getElementById("drawer-title").textContent = title;
    document.getElementById("drawer-body").innerHTML = html;
    document.getElementById("drawer-backdrop").classList.remove("hidden");
    document.getElementById("side-drawer").classList.remove("hidden");
  },

  closeDrawer() {
    document.getElementById("drawer-backdrop").classList.add("hidden");
    document.getElementById("side-drawer").classList.add("hidden");
  },

  openModal(title, html) {
    document.getElementById("modal-title").textContent = title;
    document.getElementById("modal-body").innerHTML = html;
    document.getElementById("modal-backdrop").classList.remove("hidden");
  },

  closeModal() {
    document.getElementById("modal-backdrop").classList.add("hidden");
  },
};

window.addEventListener("DOMContentLoaded", () => App.init());
